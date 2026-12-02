"""FreeReps iOS App 的接收端：App 从 Apple 健康读数据发过来，这里代替 FreeReps 自己的 Go 服务端。
接口形状照 meltforce/freereps 的服务端（server/internal/server/handlers.go、ingest/health/provider.go）。
只存体重、活动、步数、静息心率、锻炼分钟、睡眠；别的收下不存，算进 skipped。不要令牌：中间件只放行本机和 *.ts.net。"""
import math
from datetime import date, datetime, timezone

from fastapi import APIRouter, Body, Depends, HTTPException, Request

from workbench import events
from workbench.config import load_config
from workbench.gym import body


def _note(request: Request) -> None:
    """App 每来一次在库旁边的 freereps.log 记一行：没新数据时 ingest 是空的，只有这里看得出手机来没来过。
    shortcut: 文件只增不减，一天几十行；哪天嫌大再按月切。"""
    try:
        with open(load_config().db_path.parent / "freereps.log", "a", encoding="utf-8") as f:
            f.write(f"{datetime.now().isoformat(timespec='seconds')} {request.method} {request.url.path}\n")
    except OSError:
        pass  # 记不上不影响同步


router = APIRouter(dependencies=[Depends(_note)])

METRICS = {"step_count": "steps", "active_energy": "active_kcal", "apple_exercise_time": "exercise_min",
           "resting_heart_rate": "resting_hr"}  # FreeReps 名 → health_daily 名
WEIGHT, SLEEP = "weight_body_mass", "sleep_analysis"
ENABLED = {*METRICS, WEIGHT, SLEEP}
ASLEEP = {1, 3, 4, 5}  # HKCategoryValueSleepAnalysis：1 asleep unspecified、3 core、4 deep、5 REM；0 在床上、2 醒着不算
SUMMARY = {"active_energy": "summary_active_kcal", "active_energy_goal": "summary_move_goal",
           "exercise_time": "summary_exercise_min"}
BAD = "payload 格式不对（malformed payload）"
IGNORED = ("ecg_recordings", "audiograms", "medications", "vision_prescriptions", "state_of_mind")
# App 认得的全部 metric 名（app/Sources/FreeReps/Models/FreeRepsPayload.swift 的 hkToFreeRepsMetricName + 睡眠）。
# 不在单子里的 App 当成「开着」照发，所以关掉的也要列出来。
ALL_METRICS = """sleep_analysis
step_count distance_walking_running distance_cycling distance_swimming distance_wheelchair
basal_energy_burned active_energy flights_climbed apple_exercise_time apple_move_time apple_stand_time
push_count swimming_stroke_count distance_downhill_snow_sports time_in_daylight physical_effort
estimated_workout_effort_score workout_effort_score weight_body_mass body_mass_index body_fat_percentage
height lean_body_mass waist_circumference apple_sleeping_wrist_temperature heart_rate resting_heart_rate
walking_heart_rate_average heart_rate_variability blood_oxygen_saturation body_temperature
basal_body_temperature respiratory_rate blood_pressure_systolic blood_pressure_diastolic
peripheral_perfusion_index electrodermal_activity heart_rate_recovery_one_minute atrial_fibrillation_burden
vo2_max walking_speed walking_step_length walking_asymmetry_percentage walking_double_support_percentage
stair_ascent_speed stair_descent_speed six_minute_walk_test_distance running_stride_length
running_vertical_oscillation running_ground_contact_time running_power running_speed apple_walking_steadiness
cycling_speed cycling_power cycling_functional_threshold_power cycling_cadence blood_glucose insulin_delivery
blood_alcohol_content number_of_times_fallen environmental_audio_exposure headphone_audio_exposure
forced_vital_capacity forced_expiratory_volume_1 peak_expiratory_flow_rate inhaler_usage uv_exposure
dietary_energy_consumed dietary_protein dietary_carbohydrates dietary_fat_total dietary_fat_saturated
dietary_fat_monounsaturated dietary_fat_polyunsaturated dietary_sugar dietary_fiber dietary_cholesterol
dietary_sodium dietary_calcium dietary_phosphorus dietary_magnesium dietary_potassium dietary_iron
dietary_zinc dietary_manganese dietary_copper dietary_selenium dietary_chromium dietary_molybdenum
dietary_iodine dietary_vitamin_a dietary_vitamin_b6 dietary_vitamin_b12 dietary_vitamin_c dietary_vitamin_d
dietary_vitamin_e dietary_vitamin_k dietary_thiamin dietary_riboflavin dietary_niacin
dietary_pantothenic_acid dietary_folate dietary_biotin dietary_caffeine dietary_water dietary_chloride
underwater_depth water_temperature""".split()

# 同一个 uid 重发：值或时间变了才算改了一行（total_changes 只数真改的）
UPSERT = ('INSERT INTO health_samples(uid, metric, start, "end", value) VALUES(?,?,?,?,?) '
          'ON CONFLICT(uid) DO UPDATE SET metric=excluded.metric, start=excluded.start, "end"=excluded."end", '
          'value=excluded.value WHERE value IS NOT excluded.value OR start IS NOT excluded.start '
          'OR "end" IS NOT excluded."end"')


def _local(s) -> datetime:
    """`yyyy-MM-dd HH:mm:ss Z`（App 的 haeDate）→ 本机时区的时间。"""
    return datetime.strptime(s, "%Y-%m-%d %H:%M:%S %z").astimezone()


def _iso(t: datetime) -> str:
    return t.isoformat(timespec="seconds")


def _qty(q) -> float | None:
    return q.get("qty") if isinstance(q, dict) else None


def _db():
    return body.connect(load_config().db_path)


@router.get("/api/v1/version")
def version():
    return {"server": "freereps", "version": "workbench"}  # App「测试连接」第一步要认出这是 FreeReps


@router.get("/api/v1/me")
def me():
    return {"login": "workbench", "display_name": "工作台", "is_admin": True, "auth_enabled": False}


@router.get("/api/v1/allowlist")
def allowlist():
    return [{"metric_name": n, "enabled": n in ENABLED} for n in ALL_METRICS]


@router.post("/api/v1/ingest")
@router.post("/api/v1/ingest/")
def ingest(payload: dict = Body(...)):
    try:
        samples, sleep, summaries, workouts, weights, res = _parse(payload)
    except (AttributeError, KeyError, TypeError, ValueError):  # 真 App 不会发；别的客户端发坏了说 400，不是 500
        raise HTTPException(400, BAD)

    db = _db()
    with db:  # 一次请求一个事务；先拿写锁，同时来的请求排队，重算每日汇总时不会读到一半
        db.execute("BEGIN IMMEDIATE")
        for key, rows in (("metrics_inserted", samples), ("category_samples_inserted", sleep),
                          ("activity_summaries_inserted", summaries)):
            before = db.total_changes
            db.executemany(UPSERT, rows)
            res[key] = db.total_changes - before
        before = db.total_changes
        db.executemany("INSERT OR REPLACE INTO health_workouts VALUES(?,?,?,?,?,?,?)", workouts)
        res["workouts_inserted"] = db.total_changes - before
        body.recompute_daily(db, {body.sample_day(m, a, b) for _, m, a, b, _ in samples + sleep + summaries})
    res["sleep_stages_inserted"] = res["category_samples_inserted"]

    last = {}
    for t, kg in sorted(weights.items()):  # 同一天称了几次取最后一次
        last[t.date()] = round(kg, 1)
    changed = [d for d, kg in last.items() if body.log_weight(db, d, kg, source="health")]
    if changed:
        body.maybe_adjust(db, date.today())
        res["metrics_inserted"] += len(changed)
    if changed or any(res[k] for k in ("metrics_inserted", "category_samples_inserted", "activity_summaries_inserted",
                                        "workouts_inserted")):
        events.publish("gym")
    return res


def _parse(payload: dict):
    data = payload.get("data") if isinstance(payload.get("data"), dict) else {}
    res = {"metrics_received": 0, "metrics_inserted": 0, "metrics_skipped": 0, "metrics_rejected": 0,
           "sleep_stages_inserted": 0, "category_samples_inserted": 0, "workouts_received": 0,
           "workouts_inserted": 0, "activity_summaries_inserted": 0}
    samples, sleep, summaries, workouts, weights = [], [], [], [], {}
    for m in data.get("metrics") or []:
        name, pts = m.get("name"), m.get("data") or []
        res["metrics_received"] += len(pts)
        if name not in METRICS and name != WEIGHT:
            res["metrics_skipped"] += len(pts)
            continue
        for p in pts:
            try:
                t, v = _local(p["date"]), float(p["qty"])
            except (KeyError, TypeError, ValueError):
                res["metrics_skipped"] += 1
                continue
            if not math.isfinite(v):  # json 收 NaN；存进去是 NULL，那天以后每次重算都会报错
                res["metrics_skipped"] += 1
                continue
            if name == WEIGHT:
                if not 30 <= v <= 250:
                    res["metrics_skipped"] += 1
                    continue
                weights[t] = v
                continue
            # 步数、活动是按小时的汇总格，没有 source_uuid：用「名字|时间|来源」当 uid，同一格重发（值变大了）是替换
            uid = p.get("source_uuid") or f"{name}|{_iso(t)}|{p.get('source_bundle') or p.get('source_name') or ''}"
            samples.append((uid, METRICS[name], _iso(t), _iso(t), v))
    for s in data.get("category_samples") or []:
        if "sleep" not in str(s.get("type", "")).lower() or s.get("value") not in ASLEEP:
            continue
        try:
            a, b = _local(s["start_date"]), _local(s["end_date"])
        except (KeyError, TypeError, ValueError):
            continue
        sleep.append((str(s.get("id") or f"sleep|{_iso(a)}"), "sleep_min", _iso(a), _iso(b), (b - a).total_seconds() / 60))
    for a in data.get("activity_summaries") or []:
        try:
            d = date.fromisoformat(a["date"]).isoformat()
        except (KeyError, TypeError, ValueError):
            continue
        for k, metric in SUMMARY.items():
            if a.get(k) and math.isfinite(float(a[k])):  # 0：那天没戴表，不当真（否则会把每天消耗的平均拉低、活动目标变 0）
                summaries.append((f"{metric}|{d}", metric, d, d, float(a[k])))
    for w in data.get("workouts") or []:
        res["workouts_received"] += 1
        try:
            workouts.append((str(w["id"]), w.get("name"), _iso(_local(w["start"])), _iso(_local(w["end"])),
                             w.get("duration"), _qty(w.get("activeEnergyBurned")), _qty((w.get("heartRate") or {}).get("avg"))))
        except (KeyError, TypeError, ValueError):
            continue
    res["metrics_skipped"] += sum(len(data.get(k) or []) for k in IGNORED)
    return samples, sleep, summaries, workouts, weights, res


def _rfc(s: str) -> str:
    """存的是本机 ISO（活动汇总只有日期）→ App 要的 RFC 3339。"""
    return _iso(datetime.fromisoformat(s).astimezone())


@router.get("/api/v1/sync-state")
def sync_state():
    """每类数据存到哪一刻；App 重装或换手机时从这里接着补传（它自己再往回退 7 天）。"""
    db = _db()
    q = lambda sql, *a: db.execute(sql, a).fetchone()  # noqa: E731
    cps = [("metrics", fr, *q("SELECT MAX(start), COUNT(*) FROM health_samples WHERE metric=?", ours))
           for fr, ours in METRICS.items()]
    cps += [("metrics", WEIGHT, *q("SELECT MAX(day), COUNT(*) FROM body_weight WHERE source='health'")),
            ("category_samples", "", *q("SELECT MAX(start), COUNT(*) FROM health_samples WHERE metric='sleep_min'")),
            ("activity_summaries", "", *q("SELECT MAX(start), COUNT(DISTINCT start) FROM health_samples "
                                          "WHERE metric LIKE 'summary_%'")),
            ("workouts", "", *q("SELECT MAX(start), COUNT(*) FROM health_workouts"))]
    return {"client": "freereps-ios", "server_now": _iso(datetime.now(timezone.utc)),
            "checkpoints": [{"domain": d, **({"item": i} if i else {}), "newest_sample": _rfc(t), "row_count": n}
                            for d, i, t, n in cps if t]}
