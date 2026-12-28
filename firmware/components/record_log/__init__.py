"""測定値の端末内記録（DSN-0040 / DSN-0044）と、PC からの読み出し（DSN-0013）。

- 1分ごとの測定値を ESP32 のフラッシュ（パーティション datalog）にためる。
  パーティションは firmware/partitions.csv で定義し、フラッシュ暗号化の対象にする（DSN-0046）。
- SNTP で時刻が合ったら、その時刻を記録する（PC 側で記録の日時を決めるのに使う）。
- PC は API のアクション read_records から fill_response() を呼んで記録を読み出す。
"""

import esphome.codegen as cg
from esphome.components import sensor, time as time_
import esphome.config_validation as cv
from esphome.const import CONF_ID, CONF_TIME_ID

CODEOWNERS: list[str] = []
DEPENDENCIES = ["esp32"]
# fill_response() が API の応答（JSON）を作る
AUTO_LOAD = ["json"]

CONF_CO2 = "co2"
CONF_TEMPERATURE = "temperature"
CONF_HUMIDITY = "humidity"

record_log_ns = cg.esphome_ns.namespace("record_log")
RecordLog = record_log_ns.class_("RecordLog", cg.Component)

CONFIG_SCHEMA = cv.Schema(
    {
        cv.GenerateID(): cv.declare_id(RecordLog),
        cv.Required(CONF_TIME_ID): cv.use_id(time_.RealTimeClock),
        cv.Required(CONF_CO2): cv.use_id(sensor.Sensor),
        cv.Required(CONF_TEMPERATURE): cv.use_id(sensor.Sensor),
        cv.Required(CONF_HUMIDITY): cv.use_id(sensor.Sensor),
    }
).extend(cv.COMPONENT_SCHEMA)


async def to_code(config):
    var = cg.new_Pvariable(config[CONF_ID])
    await cg.register_component(var, config)

    cg.add(var.set_time(await cg.get_variable(config[CONF_TIME_ID])))
    cg.add(var.set_co2_sensor(await cg.get_variable(config[CONF_CO2])))
    cg.add(var.set_temperature_sensor(await cg.get_variable(config[CONF_TEMPERATURE])))
    cg.add(var.set_humidity_sensor(await cg.get_variable(config[CONF_HUMIDITY])))
