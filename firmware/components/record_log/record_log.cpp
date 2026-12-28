#include "record_log.h"

#include <algorithm>
#include <cinttypes>
#include <climits>
#include <cmath>
#include <cstring>

#include <esp_flash_encrypt.h>
#include <esp_random.h>
#include <esp_timer.h>

#include "esphome/core/application.h"
#include "esphome/core/log.h"

namespace esphome::record_log {

static const char *const TAG = "record_log";

static constexpr uint32_t SECTOR_SIZE = 4096;
static constexpr uint32_t SLOTS_PER_SECTOR = SECTOR_SIZE / sizeof(Record);  // 256（0番の枠は見出し）
static constexpr uint32_t SECTOR_MAGIC = 0x314C4443;                     // "CDL1"
// API の応答の形式の版（PC 側の device_protocol.py の FORMAT_VERSION と同じ値）
static constexpr unsigned FORMAT_VERSION = 2;
// 1回の応答で返す記録の上限（PC 側の DEVICE_READ_BATCH と同じ値）。ESPHome は応答の JSON を
// 5,120 バイトで切り詰める（json_util.cpp）。最長の記録 53 文字×64 件＋見出し約 150 文字で約 3,540 バイト
static constexpr uint32_t MAX_RECORDS_PER_RESPONSE = 64;
// 1回の応答で調べる枠の上限。書き込みに失敗した枠が続いても、応答に時間をかけすぎない
static constexpr uint32_t MAX_SLOTS_PER_RESPONSE = 1024;

static constexpr uint16_t NO_CO2 = 0xFFFF;
static constexpr int16_t NO_TEMP = 0x7FFF;
static constexpr uint16_t NO_HUM = 0xFFFF;

static uint32_t uptime_s() { return static_cast<uint32_t>(esp_timer_get_time() / 1000000LL); }

static uint8_t crc8(const uint8_t *data, size_t length) {
  uint8_t crc = 0;
  for (size_t i = 0; i < length; i++) {
    crc ^= data[i];
    for (int bit = 0; bit < 8; bit++)
      crc = (crc & 0x80) ? static_cast<uint8_t>((crc << 1) ^ 0x07) : static_cast<uint8_t>(crc << 1);
  }
  return crc;
}

static uint8_t record_crc(const Record &record) {
  Record copy = record;
  copy.crc = 0;
  return crc8(reinterpret_cast<const uint8_t *>(&copy), sizeof(copy));
}

static bool is_erased(const void *data, size_t length) {
  const auto *bytes = static_cast<const uint8_t *>(data);
  for (size_t i = 0; i < length; i++) {
    if (bytes[i] != 0xFF)
      return false;
  }
  return true;
}

static bool is_valid(const Record &record) {
  return (record.type == RECORD_READING || record.type == RECORD_BOOT || record.type == RECORD_SYNC) &&
         record.crc == record_crc(record);
}

static uint16_t to_u16(float value, float scale, uint16_t missing) {
  if (std::isnan(value))
    return missing;
  const long scaled = lroundf(value * scale);
  if (scaled < 0 || scaled >= missing)
    return missing;
  return static_cast<uint16_t>(scaled);
}

static int16_t to_i16(float value, float scale) {
  if (std::isnan(value))
    return NO_TEMP;
  const long scaled = lroundf(value * scale);
  if (scaled <= INT16_MIN || scaled >= NO_TEMP)
    return NO_TEMP;
  return static_cast<int16_t>(scaled);
}

static Record blank_record(uint16_t boot, RecordType type) {
  Record record;
  memset(&record, 0xFF, sizeof(record));
  record.boot = boot;
  record.type = type;
  record.uptime_s = uptime_s();
  return record;
}

static const char *flash_encryption_mode() {
  switch (esp_get_flash_encryption_mode()) {
    case ESP_FLASH_ENC_MODE_DEVELOPMENT:
      return "development";
    case ESP_FLASH_ENC_MODE_RELEASE:
      return "release";
    default:
      return "disabled";
  }
}

// 値があればその値を、なければ null を足す（packed な構造体の欄は参照で渡せないので値で受ける）
template<typename T> static void add_or_null(JsonArray item, T value, T missing) {
  if (value != missing) {
    item.add(value);
  } else {
    item.add(nullptr);
  }
}

// 応答の1件：[id, boot, 種類, uptime_s, a, b, c]
static void add_record(JsonArray records, uint32_t id, const Record &record) {
  const uint16_t boot = record.boot;
  const uint8_t type = record.type;
  const uint32_t uptime = record.uptime_s;
  JsonArray item = records.add<JsonArray>();
  item.add(id);
  item.add(boot);
  item.add(type);
  item.add(uptime);
  if (type == RECORD_READING) {
    add_or_null<uint16_t>(item, record.data.reading.co2, NO_CO2);
    add_or_null<int16_t>(item, record.data.reading.temp10, NO_TEMP);
    add_or_null<uint16_t>(item, record.data.reading.hum10, NO_HUM);
    return;
  }
  if (type == RECORD_SYNC) {
    const uint32_t epoch = record.data.time.epoch;
    item.add(epoch);
  } else {  // RECORD_BOOT は値を持たない
    item.add(nullptr);
  }
  item.add(nullptr);
  item.add(nullptr);
}

// --- 起動・ループ ------------------------------------------------------------

void RecordLog::setup() {
  if (!this->open_log_()) {
    this->mark_failed();
    return;
  }
  this->restore_boot_number_();
  this->write_record_(blank_record(this->boot_, RECORD_BOOT));
  ESP_LOGI(TAG, "Boot %u", this->boot_);

  // scd4x は1回の更新で CO2・温度・湿度を続けて出すので、次のループで1件にまとめて書く
  this->co2_->add_on_state_callback([this](float) { this->reading_pending_ = true; });
  this->temperature_->add_on_state_callback([this](float) { this->reading_pending_ = true; });
  this->humidity_->add_on_state_callback([this](float) { this->reading_pending_ = true; });
  this->time_->add_on_time_sync_callback([this]() { this->on_time_sync_(); });
}

void RecordLog::loop() {
  if (this->reading_pending_) {
    this->reading_pending_ = false;
    this->write_reading_();
  }
}

void RecordLog::dump_config() {
  ESP_LOGCONFIG(TAG, "Record log:");
  if (this->partition_ == nullptr) {
    ESP_LOGCONFIG(TAG, "  Partition '%s' not found", PARTITION_LABEL);
    return;
  }
  ESP_LOGCONFIG(TAG,
                "  Partition: %" PRIu32 " KB (%" PRIu32 " records), encrypted: %s\n"
                "  Flash encryption: %s\n"
                "  Log uid: %" PRIu32 "\n"
                "  Boot: %u\n"
                "  Stored ids: %" PRIu32 " to %" PRIu32,
                static_cast<uint32_t>(this->partition_->size / 1024), this->num_sectors_ * (SLOTS_PER_SECTOR - 1),
                this->partition_->encrypted ? "yes" : "no", flash_encryption_mode(), this->log_uid_, this->boot_,
                this->oldest_id_(), this->next_id_());
}

// --- 記録領域 ----------------------------------------------------------------

bool RecordLog::open_log_() {
  this->partition_ = esp_partition_find_first(
      ESP_PARTITION_TYPE_DATA, static_cast<esp_partition_subtype_t>(PARTITION_SUBTYPE), PARTITION_LABEL);
  if (this->partition_ == nullptr) {
    ESP_LOGE(TAG, "Record partition '%s' not found", PARTITION_LABEL);
    return false;
  }
  this->num_sectors_ = this->partition_->size / SECTOR_SIZE;
  if (this->num_sectors_ < 2) {
    ESP_LOGE(TAG, "Record partition is too small");
    return false;
  }

  // 通し番号が一番大きい区画を探す（そこが書き込み中の区画）
  bool found = false;
  uint32_t best_seq = 0;
  uint32_t best_uid = 0;
  for (uint32_t index = 0; index < this->num_sectors_; index++) {
    SectorHeader header;
    if (esp_partition_read(this->partition_, index * SECTOR_SIZE, &header, sizeof(header)) != ESP_OK)
      continue;
    if (header.magic != SECTOR_MAGIC || header.seq % this->num_sectors_ != index)
      continue;
    if (!found || header.seq > best_seq) {
      found = true;
      best_seq = header.seq;
      best_uid = header.log_uid;
    }
  }
  if (!found)
    return this->format_log_();

  this->log_uid_ = best_uid;
  this->current_seq_ = best_seq;

  // 残っている一番古い区画
  const uint32_t first =
      this->current_seq_ >= this->num_sectors_ - 1 ? this->current_seq_ - (this->num_sectors_ - 1) : 0;
  this->oldest_seq_ = this->current_seq_;
  for (uint32_t seq = first; seq < this->current_seq_; seq++) {
    SectorHeader header;
    if (esp_partition_read(this->partition_, (seq % this->num_sectors_) * SECTOR_SIZE, &header, sizeof(header)) ==
            ESP_OK &&
        header.magic == SECTOR_MAGIC && header.log_uid == this->log_uid_ && header.seq == seq) {
      this->oldest_seq_ = seq;
      break;
    }
  }

  // 書き込み中の区画の、最初の空き枠
  this->next_slot_ = SLOTS_PER_SECTOR;
  for (uint32_t slot = 1; slot < SLOTS_PER_SECTOR; slot++) {
    if (this->slot_is_erased_(this->current_seq_, slot)) {
      this->next_slot_ = slot;
      break;
    }
  }
  return true;
}

bool RecordLog::format_log_() {
  this->log_uid_ = esp_random();
  if (this->log_uid_ == 0 || this->log_uid_ == UINT32_MAX)
    this->log_uid_ = 1;
  this->current_seq_ = 0;
  this->oldest_seq_ = 0;
  this->next_slot_ = 1;

  if (esp_partition_erase_range(this->partition_, 0, SECTOR_SIZE) != ESP_OK) {
    ESP_LOGE(TAG, "Failed to erase the first record sector");
    return false;
  }
  const SectorHeader header{SECTOR_MAGIC, this->log_uid_, 0, UINT32_MAX};
  if (esp_partition_write(this->partition_, 0, &header, sizeof(header)) != ESP_OK) {
    ESP_LOGE(TAG, "Failed to write the first record sector header");
    return false;
  }
  ESP_LOGI(TAG, "Started a new record log (uid %" PRIu32 ")", this->log_uid_);
  return true;
}

bool RecordLog::advance_sector_() {
  const uint32_t seq = this->current_seq_ + 1;
  const uint32_t offset = (seq % this->num_sectors_) * SECTOR_SIZE;
  if (esp_partition_erase_range(this->partition_, offset, SECTOR_SIZE) != ESP_OK) {
    ESP_LOGE(TAG, "Failed to erase record sector %" PRIu32, seq);
    return false;
  }
  const SectorHeader header{SECTOR_MAGIC, this->log_uid_, seq, UINT32_MAX};
  if (esp_partition_write(this->partition_, offset, &header, sizeof(header)) != ESP_OK) {
    ESP_LOGE(TAG, "Failed to write record sector header %" PRIu32, seq);
    return false;
  }
  this->current_seq_ = seq;
  this->next_slot_ = 1;
  // 上書きした区画の記録は消える
  if (seq >= this->num_sectors_ && this->oldest_seq_ < seq - this->num_sectors_ + 1)
    this->oldest_seq_ = seq - this->num_sectors_ + 1;
  return true;
}

bool RecordLog::write_record_(Record record) {
  if (this->next_slot_ >= SLOTS_PER_SECTOR && !this->advance_sector_())
    return false;
  record.crc = record_crc(record);
  const uint32_t offset = (this->current_seq_ % this->num_sectors_) * SECTOR_SIZE + this->next_slot_ * sizeof(Record);
  const esp_err_t err = esp_partition_write(this->partition_, offset, &record, sizeof(record));
  // 失敗しても枠は進める（書きかけの枠に上書きしない）。読み出しでは CRC の合わない枠を飛ばす
  this->next_slot_++;
  if (err != ESP_OK) {
    ESP_LOGW(TAG, "Failed to write a record: %s", esp_err_to_name(err));
    return false;
  }
  return true;
}

bool RecordLog::read_record_(uint32_t seq, uint32_t slot, Record *record) {
  const uint32_t offset = (seq % this->num_sectors_) * SECTOR_SIZE + slot * sizeof(Record);
  return esp_partition_read(this->partition_, offset, record, sizeof(*record)) == ESP_OK;
}

bool RecordLog::slot_is_erased_(uint32_t seq, uint32_t slot) {
  // 暗号化された領域でも、消去したままかどうかは復号せずに読んで判定する
  uint8_t raw[sizeof(Record)];
  const uint32_t offset = (seq % this->num_sectors_) * SECTOR_SIZE + slot * sizeof(Record);
  return esp_partition_read_raw(this->partition_, offset, raw, sizeof(raw)) == ESP_OK && is_erased(raw, sizeof(raw));
}

uint32_t RecordLog::next_id_() const {
  if (this->next_slot_ >= SLOTS_PER_SECTOR)
    return (this->current_seq_ + 1) * SLOTS_PER_SECTOR + 1;
  return this->current_seq_ * SLOTS_PER_SECTOR + this->next_slot_;
}

uint32_t RecordLog::oldest_id_() const { return this->oldest_seq_ * SLOTS_PER_SECTOR + 1; }

void RecordLog::restore_boot_number_() {
  // 一番新しい有効な記録の起動番号の次を、今回の起動番号にする
  for (uint32_t seq = this->current_seq_ + 1; seq-- > this->oldest_seq_;) {
    const uint32_t end_slot = seq == this->current_seq_ ? this->next_slot_ : SLOTS_PER_SECTOR;
    for (uint32_t slot = end_slot; slot-- > 1;) {
      Record record;
      if (this->read_record_(seq, slot, &record) && is_valid(record)) {
        this->boot_ = static_cast<uint16_t>(record.boot + 1);
        return;
      }
    }
    App.feed_wdt();
  }
  this->boot_ = 0;
}

// --- 記録の作成 --------------------------------------------------------------

void RecordLog::write_reading_() {
  Record record = blank_record(this->boot_, RECORD_READING);
  record.data.reading.co2 = to_u16(this->co2_->state, 1.0f, NO_CO2);
  record.data.reading.temp10 = to_i16(this->temperature_->state, 10.0f);
  record.data.reading.hum10 = to_u16(this->humidity_->state, 10.0f, NO_HUM);
  if (record.data.reading.co2 == NO_CO2 && record.data.reading.temp10 == NO_TEMP &&
      record.data.reading.hum10 == NO_HUM)
    return;
  this->write_record_(record);
}

void RecordLog::on_time_sync_() {
  // 起動の開始時刻は1回分かれば決まるので、SYNC 記録は起動ごとに1件だけ書く（DSN-0045）
  if (this->synced_)
    return;
  const ESPTime now = this->time_->now();
  if (!now.is_valid())
    return;
  Record record = blank_record(this->boot_, RECORD_SYNC);
  record.data.time.epoch = static_cast<uint32_t>(now.timestamp);
  this->synced_ = this->write_record_(record);
  ESP_LOGI(TAG, "Time synchronized; recorded for boot %u", this->boot_);
}

// --- PC からの読み出し（DSN-0013） ------------------------------------------------

void RecordLog::fill_response(JsonObject root, int32_t from_id, int32_t max_count) {
  if (this->is_failed())
    return;
  const uint32_t oldest = this->oldest_id_();
  const uint32_t next = this->next_id_();
  root["version"] = FORMAT_VERSION;
  root["log_uid"] = this->log_uid_;
  root["boot"] = this->boot_;
  root["uptime_s"] = uptime_s();
  root["oldest_id"] = oldest;
  root["next_id"] = next;
  JsonArray records = root["records"].to<JsonArray>();

  uint32_t id = std::max(from_id > 0 ? static_cast<uint32_t>(from_id) : 0U, oldest);
  uint32_t left = max_count > 0 ? std::min(static_cast<uint32_t>(max_count), MAX_RECORDS_PER_RESPONSE) : 0;
  uint32_t examined = 0;
  while (left > 0 && id < next && examined < MAX_SLOTS_PER_RESPONSE) {
    const uint32_t seq = id / SLOTS_PER_SECTOR;
    const uint32_t slot = id % SLOTS_PER_SECTOR;
    id++;
    if (slot == 0)  // 見出しの枠
      continue;
    examined++;
    Record record;
    // 書き込みに失敗した枠（空のまま・書きかけ）は飛ばす
    if (!this->read_record_(seq, slot, &record) || !is_valid(record))
      continue;
    add_record(records, id - 1, record);
    left--;
  }
  root["resume_id"] = id;
}

}  // namespace esphome::record_log
