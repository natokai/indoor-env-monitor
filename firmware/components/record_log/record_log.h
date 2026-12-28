#pragma once

// 測定値の端末内記録（DSN-0040 / DSN-0044）と、PC からの読み出し（DSN-0013）。
//
// 記録の形式（フラッシュ上）
//   - パーティション "datalog"（firmware/partitions.csv。フラッシュ暗号化の対象）を 4KB の区画に分け、
//     輪のように順に使う（古い区画から上書き）。
//   - 区画の先頭 16 バイトは見出し（SectorHeader）。残りの 255 枠に 16 バイトの記録（Record）を書く。
//   - 記録の番号 id = 区画の通し番号 seq × 256 + 枠番号（1〜255）。増える一方なので PC 側の取り込み位置に使う。
//   - 各記録は「何回目の起動か（boot）」と「起動からの秒数（uptime_s）」を持つ。日時は PC 側で決める。
//     SNTP で時刻が合ったら SYNC 記録（そのときの UNIX 時刻）を書き、PC はそこから起動の開始時刻を求める。
//   - 暗号化された領域では、消去したままの枠を復号して読むと意味のないデータになる。
//     空き枠の判定だけは復号せずに読む（esp_partition_read_raw）。
//
// PC からの読み出し（API のアクション read_records の応答。JSON）
//   {"version": 2, "log_uid": .., "boot": .., "uptime_s": .., "oldest_id": .., "next_id": ..,
//    "resume_id": .., "records": [[id, boot, 種類, uptime_s, a, b, c], ...]}
//   測定値：a = CO2[ppm]、b = 温度[℃]×10、c = 湿度[%]×10（値がなければ null）
//   SYNC  ：a = UNIX 時刻、b・c は null        BOOT：a・b・c とも null
//   続きは resume_id から頼む。resume_id = next_id なら読み終わり。

#include <cstdint>

#include <esp_partition.h>

#include "esphome/components/json/json_util.h"
#include "esphome/components/sensor/sensor.h"
#include "esphome/components/time/real_time_clock.h"
#include "esphome/core/component.h"

namespace esphome::record_log {

// firmware/partitions.csv の datalog の行と同じ値
static constexpr const char *PARTITION_LABEL = "datalog";
static constexpr uint8_t PARTITION_SUBTYPE = 0x40;

enum RecordType : uint8_t {
  RECORD_READING = 1,  // 測定値
  RECORD_BOOT = 2,     // 起動の印（値なし）
  RECORD_SYNC = 3,     // SNTP で時刻が合った（data.time.epoch：そのときの UNIX 時刻）
};

struct __attribute__((packed)) Record {
  uint16_t boot;
  uint8_t type;
  uint8_t crc;  // この欄を 0 として計算した CRC-8
  uint32_t uptime_s;
  union {
    struct __attribute__((packed)) {
      uint16_t co2;     // ppm。無効は 0xFFFF
      int16_t temp10;   // ℃×10。無効は 0x7FFF
      uint16_t hum10;   // %×10。無効は 0xFFFF
      uint16_t unused;
    } reading;
    struct __attribute__((packed)) {
      uint32_t epoch;
      uint32_t unused;
    } time;
  } data;
};
static_assert(sizeof(Record) == 16, "Record must be 16 bytes (the unit of encrypted flash writes)");

struct __attribute__((packed)) SectorHeader {
  uint32_t magic;
  uint32_t log_uid;  // 記録領域を初期化したときの乱数（PC 側で記録を区別する）
  uint32_t seq;      // 区画の通し番号。区画の位置は seq % 区画数
  uint32_t unused;
};
static_assert(sizeof(SectorHeader) == sizeof(Record), "header must fill slot 0");

class RecordLog : public Component {
 public:
  void setup() override;
  void loop() override;
  void dump_config() override;
  // センサー（DATA）と同じ順位。時計の時刻合わせはコールバックで受けるので順序は問わない
  float get_setup_priority() const override { return setup_priority::DATA; }

  void set_time(time::RealTimeClock *time) { this->time_ = time; }
  void set_co2_sensor(sensor::Sensor *sensor) { this->co2_ = sensor; }
  void set_temperature_sensor(sensor::Sensor *sensor) { this->temperature_ = sensor; }
  void set_humidity_sensor(sensor::Sensor *sensor) { this->humidity_ = sensor; }

  /// API のアクション read_records から呼ぶ。from_id 以降の記録を最大 max_count 件、root に書く
  void fill_response(JsonObject root, int32_t from_id, int32_t max_count);

 protected:
  // 記録領域
  bool open_log_();
  bool format_log_();
  bool advance_sector_();
  bool write_record_(Record record);
  bool read_record_(uint32_t seq, uint32_t slot, Record *record);
  bool slot_is_erased_(uint32_t seq, uint32_t slot);
  void restore_boot_number_();
  uint32_t next_id_() const;
  uint32_t oldest_id_() const;

  // 記録の作成
  void write_reading_();
  void on_time_sync_();

  time::RealTimeClock *time_{nullptr};
  sensor::Sensor *co2_{nullptr};
  sensor::Sensor *temperature_{nullptr};
  sensor::Sensor *humidity_{nullptr};

  const esp_partition_t *partition_{nullptr};
  uint32_t num_sectors_{0};
  uint32_t log_uid_{0};
  uint32_t current_seq_{0};
  uint32_t oldest_seq_{0};
  uint32_t next_slot_{1};
  uint16_t boot_{0};

  bool reading_pending_{false};
  bool synced_{false};  // この起動で SYNC 記録を書いた
};

}  // namespace esphome::record_log
