# 本项目的地址与真太阳时校正

这里的“通过地址校正”不是在线地理编码，也不是把地址转换成一个绝对精确的天文观测值，而是一个可复现的有限地点近似流程。

1. `api/charting.py` 的 `LOCATION_PROFILES` 保存已登记地点的近似纬度、经度和 IANA 时区。输入地址会由 `_resolve_location()` 按别名匹配；接口也可以直接提供 `latitude` 和 `longitude`，这时使用自定义经度。没有匹配地点或经度时，不会强行进行校正。
2. `_apply_true_solar_time()` 用 `ZoneInfo(timezone)` 读取该日期的民用 UTC 偏移，并计算时区中央经线：`UTC 偏移小时 × 15°`。
3. 地点经度相对中央经线的差值换算为分钟：`(地点经度 − 中央经线) × 4`。这是本项目的经度修正项，因为地球自转约每 1° 对应 4 分钟。
4. `_equation_of_time_minutes()` 根据出生日在一年中的序号计算一个均时差近似值。总修正为“经度修正 + 均时差”，只有用户勾选“应用真太阳时近似校正”时才加到民用本地时间。
5. 校正后的时间会重新传给 `lunar-python` 计算节气和四柱；返回值同时保留 `civil_local_datetime`、`calculated_local_datetime`、`true_solar_correction_minutes` 和 `true_solar_time_applied`，因此页面可以核对校正前后差异。

这套实现目前是第一版工程口径：地点档案有限，历史时区、夏令时、行政区变化和更精细经纬度仍需人工复核。它不会在地址无法确认时给出看似精确的修正结果。
