# vw_train.py
import json, random
from datetime import datetime
from vowpalwabbit import pyvw

# --- NUEVO: MySQL directo  ---
import MySQLdb

DB_CFG = dict(
    host="127.0.0.1",
    user="root",
    passwd="",
    db="test2",
    charset="utf8mb4",
)

CYCLE_MIN = 436
CYCLE_MAX = 505

def fetchall_dict(cur):
    cols = [d[0] for d in cur.description]
    return [dict(zip(cols, row)) for row in cur.fetchall()]

def to_iso(dt):
    if isinstance(dt, datetime):
        return dt.strftime("%Y-%m-%dT%H:%M:%S")
    if dt is None:
        return None
    s = str(dt).strip().replace(" ", "T")
    if "." in s:
        s = s.split(".", 1)[0]
    return s

def int_or_zero(v):
    return int(v) if v is not None else 0

def load_ctx_sql(user_ids=None, nulls_as_zero=True,
                 cycle_min=CYCLE_MIN, cycle_max=CYCLE_MAX):
    """
    Devuelve exactamente la misma estructura que tu JSON:
    {"data": {
        "<user_id>": {
            "static_data": {...},
            "cyclic_data": [ {...}, ... ]   # ordenado
        },
        ...
    }}
    """
    conn = MySQLdb.connect(autocommit=True, **DB_CFG)
    try:
        with conn.cursor() as cur:
            # STATIC 
            where_static, params_static = "", []
            if user_ids:
                placeholders = ",".join(["%s"] * len(user_ids))
                where_static = f"WHERE user_id IN ({placeholders})"
                params_static = list(user_ids)

            cur.execute(f"""
                SELECT user_id, gender, income, current_exercise, cm, am,
                       attitude, sn, pbc, intention, need_for_autonomy
                FROM model_static
                {where_static}
            """, tuple(params_static))
            static_rows = fetchall_dict(cur)

            static_map = {}
            for r in static_rows:
                if nulls_as_zero:
                    sd = {
                        "gender":            int_or_zero(r["gender"]),
                        "income":            int_or_zero(r["income"]),
                        "current_exercise":  int_or_zero(r["current_exercise"]),
                        "cm":                int_or_zero(r["cm"]),
                        "am":                int_or_zero(r["am"]),
                        "attitude":          int_or_zero(r["attitude"]),
                        "sn":                int_or_zero(r["sn"]),
                        "pbc":               int_or_zero(r["pbc"]),
                        "intention":         int_or_zero(r["intention"]),
                        "need_for_autonomy": int_or_zero(r["need_for_autonomy"]),
                    }
                else:
                    sd = {
                        "gender":            r["gender"],
                        "income":            r["income"],
                        "current_exercise":  r["current_exercise"],
                        "cm":                r["cm"],
                        "am":                r["am"],
                        "attitude":          r["attitude"],
                        "sn":                r["sn"],
                        "pbc":               r["pbc"],
                        "intention":         r["intention"],
                        "need_for_autonomy": r["need_for_autonomy"],
                    }
                static_map[r["user_id"]] = sd

            # CYCLIC 
            cyc_conds = ["user_cycle_id BETWEEN %s AND %s"]
            params_cyclic = [cycle_min, cycle_max]
            if user_ids:
                placeholders = ",".join(["%s"] * len(user_ids))
                cyc_conds.append(f"user_id IN ({placeholders})")
                params_cyclic.extend(user_ids)
            where_cyclic = "WHERE " + " AND ".join(cyc_conds)

            cur.execute(f"""
                SELECT user_id, user_cycle_id, routine_id, session_date, total_time,
                       feeling, difficulty, intention, reward
                FROM model_cyclic_sessions
                {where_cyclic}
                ORDER BY user_id, user_cycle_id, routine_id, session_date ASC
            """, tuple(params_cyclic))
            cyc_rows = fetchall_dict(cur)

            cyclic_map = {}
            for r in cyc_rows:
                u = r["user_id"]
                item = {
                    "user_cycle_id": int_or_zero(r["user_cycle_id"]),
                    "routine_id":    int_or_zero(r["routine_id"]),
                    "session_date":  to_iso(r["session_date"]),
                    "total_time":    int_or_zero(r["total_time"]) if nulls_as_zero else r["total_time"],
                    "feeling":       int_or_zero(r["feeling"]) if nulls_as_zero else r["feeling"],
                    "difficulty":    int_or_zero(r["difficulty"]) if nulls_as_zero else r["difficulty"],
                    "intention":     int_or_zero(r["intention"]) if nulls_as_zero else r["intention"],
                    "reward":        int_or_zero(r["reward"]) if nulls_as_zero else r["reward"],
                }
                cyclic_map.setdefault(u, []).append(item)

        # Re-ordena por si acaso
        for u, items in cyclic_map.items():
            items.sort(key=lambda x: (
                x.get("user_cycle_id", 0),
                x.get("routine_id", 0),
                x.get("session_date") or ""
            ))

        # Orden estable de usuarios
        def user_sort_key(uid):
            items = cyclic_map.get(uid, [])
            if not items:
                return (10**12, 10**12, "Z")
            first = items[0]
            return (
                first.get("user_cycle_id", 10**12),
                first.get("routine_id", 10**12),
                first.get("session_date") or "Z",
            )

        all_user_ids = sorted(set(static_map.keys()) | set(cyclic_map.keys()), key=user_sort_key)

        data_out = {}
        for uid in all_user_ids:
            data_out[str(uid)] = {
                "static_data": static_map.get(uid, {
                    "gender": 0, "income": 0, "current_exercise": 0,
                    "cm": 0, "am": 0, "attitude": 0, "sn": 0,
                    "pbc": 0, "intention": 0, "need_for_autonomy": 0
                }) if nulls_as_zero else static_map.get(uid),
                "cyclic_data": cyclic_map.get(uid, [])
            }

        return {"data": data_out}
    finally:
        conn.close()


def _parse_iso(dt):
    if not dt: return None
    s = str(dt).replace("Z", "")
    try:
        return datetime.fromisoformat(s if "T" in s else s.replace(" ", "T"))
    except Exception:
        return None

def _has_info(d):
    if not isinstance(d, dict): return False
    for k in ("total_time","feeling","routine_id","difficulty","intention","reward"):
        v = d.get(k)
        if v not in (None, "", 0): return True
    return False

def pick_cyclic_record(cyclic_data):
    if not cyclic_data: return None
    if isinstance(cyclic_data, list):
        cand = [x for x in cyclic_data if _has_info(x)]
        if not cand: return None
        cand.sort(key=lambda x: _parse_iso(x.get("session_date")) or datetime.min)
        return cand[-1]
    return cyclic_data if isinstance(cyclic_data, dict) and _has_info(cyclic_data) else None

def to_vw_example(static_data, cyclic_data, actions, cb_label=None):
    s = (
        "shared |U "
        "gender:{} income:{} current_exercise:{} cm:{} am:{} attitude:{} sn:{} "
        "pbc:{} intention:{} need_for_autonomy:{}\n"
    ).format(
        int(static_data.get("gender", 0)),
        int(static_data.get("income", 0)),
        int(static_data.get("current_exercise", 0)),
        int(static_data.get("cm", 0)),
        int(static_data.get("am", 0)),
        int(static_data.get("attitude", 0)),
        int(static_data.get("sn", 0)),
        int(static_data.get("pbc", 0)),
        int(static_data.get("intention", 0)),
        int(static_data.get("need_for_autonomy", 0)),
    )
    cd = pick_cyclic_record(cyclic_data) or {}
    feats = []
    for k in ("total_time","feeling","difficulty","intention"):
        v = cd.get(k)
        if v is not None:
            try: feats.append(f"{k}:{int(v)}")
            except: pass
    if not feats: feats.append("bias:1")
    feats_common = " ".join(feats)
    ca, cost, prob = (None, None, None) if cb_label is None else cb_label
    for a in actions:
        prefix = f"0:{float(cost)}:{float(prob)} " if (cb_label is not None and a == ca) else ""
        s += f"{prefix}|A arm={a} {feats_common}\n"
        #s += f"{prefix}|A {feats_common}\n"
    return s.strip()

# --- AJUSTE: export_to_vw  ---
def export_to_vw(json_path=None, out_path="dataset.vw", actions=[1,2,3]):
    data = load_ctx_sql()["data"]  
    with open(out_path,"w",encoding="utf-8") as fo:
        for _, u in data.items():
            sd = u.get("static_data", {})
            cd = u.get("cyclic_data")
            fo.write(to_vw_example(sd, cd, actions, cb_label=None) + "\n\n")
    print(f"✅ Exportado a {out_path} (desde SQL)")

# 
def load_ctx(path):
    with open(path,"r",encoding="utf-8") as f:
        return json.load(f)["data"]

def save_ctx(data, path):
    with open(path,"w",encoding="utf-8") as f:
        json.dump({"data":data}, f, ensure_ascii=False, indent=2)

def clamp(v, lo, hi):
    try: v=int(v)
    except: v=lo
    return lo if v<lo else hi if v>hi else v

def score_from_static_and_action(sd, action):
    cm = int(sd.get("cm", 0)); am = int(sd.get("am", 0)); att = int(sd.get("attitude", 0))
    sn = int(sd.get("sn", 0)); pbc = int(sd.get("pbc", 0)); itn = int(sd.get("intention", 0))
    nfa = int(sd.get("need_for_autonomy", 0)); income = int(sd.get("income", 0))
    exercise = int(sd.get("current_exercise", 0))
    base = (cm * -0.1 + am * 0.6 + att * 1.0 + sn * 0.4 + pbc * 1.1 + itn * 2.6 + nfa * 0.6)
    mult = (1.2 + 0.2 * income - 0.1 * action + 0.3 * exercise)
    bonus = 0.1 * income + 0.1 * exercise + 0.1 * action * (itn + nfa)
    return base * mult + bonus

def simulate_total_time(sd, cd, action, noise_mu=8.0, noise_sigma=3.0, scale=1.0, bias=0.0):
    s = score_from_static_and_action(sd, action)
    t = s*scale + bias + random.gauss(noise_mu, noise_sigma)
    return max(8, int(round(t)))

def reward_from_total_time(total_time, action, thresholds):
    return 1 if total_time >= thresholds[action] else 0

def cost_from_reward(r):
    return -1.0 * float(r)

def choose_action_epsilon_greedy(vw, sd, cd, actions, epsilon):
    ex = to_vw_example(sd, cd, actions, cb_label=None)
    pmf = vw.predict(ex)
    if random.random() < epsilon:
        a = random.choice(actions); return a, 1.0/len(actions), pmf
    idx = max(range(len(pmf)), key=lambda i: pmf[i])
    return actions[idx], float(pmf[idx]), pmf

# --- AJUSTE ---
def train_with_simulation(json_path="model_data.json", model_out="model.vw",
                          epochs=10, thresholds={1:40,2:55,3:70},
                          noise_mu=0.0, noise_sigma=3.0, scale=1.0, bias=0.0,
                          epsilon=0.5, save_augmented=False):
    data = load_ctx_sql()["data"]  
    vw = pyvw.Workspace("--cb_explore_adf --cb_type mtr -q UA --epsilon 0.2 --rnd 3")
    actions = [1,2,3]
    used = 0
    for _ in range(epochs):
        for _, u in data.items():
            sd = u.get("static_data", {})
            cd_raw = u.get("cyclic_data")
            cd_use = pick_cyclic_record(cd_raw) or {}
            a, prob_logging, pmf = choose_action_epsilon_greedy(vw, sd, cd_use, actions, epsilon)

            # Usar valores reales si vienen en la fila 
            tt = cd_use.get("total_time", 0)
            cd_use["total_time"] = int(tt)
            r = cd_use.get("reward", 0)
            r = clamp(r, 0, 1)
            c = cost_from_reward(r)

            #  registramos la acción elegida como routine_id
            cd_sim = dict(cd_use)
            cd_sim["routine_id"] = a
            cd_sim["total_time"] = tt
            cd_sim["session_date"] = datetime.utcnow().isoformat()

            ex = to_vw_example(sd, cd_sim, actions, (a, c, prob_logging))
            vw.learn(ex); used += 1

            if save_augmented:
                if isinstance(u.get("cyclic_data"), list): u["cyclic_data"].append(cd_sim)
                else: u["cyclic_data"]=cd_sim

    vw.save(model_out)
    if save_augmented:
        save_ctx(data, "model_data_augmented.json")
    print(f"✅ Entrenamiento listo (ejemplos aprendidos: {used})")

def predict(json_path="model_data.json", model_path="model.vw", thresholds={1:40,2:55,3:70}):
    data = load_ctx_sql()["data"] 
    vw = pyvw.Workspace(f"--cb_explore_adf -i {model_path}")
    actions = [1,2,3]
    out = {}
    for uid, u in data.items():
        sd = u.get("static_data", {})
        cd_raw = u.get("cyclic_data")
        cd_use = pick_cyclic_record(cd_raw) or {}
        user_cycle_id = cd_use.get("user_cycle_id", 0)
        ex = to_vw_example(sd, cd_use, actions, cb_label=None)
        pmf = vw.predict(ex)
        feasible_idx = [i for i,a in enumerate(actions) if score_from_static_and_action(sd,a) >= thresholds[a]]
        idx = max(feasible_idx, key=lambda i: pmf[i]) if feasible_idx else max(range(len(pmf)), key=lambda i: pmf[i])
        out[uid] = {"pmf": pmf, "best_action": int(actions[idx]), "user_cycle_id": int(user_cycle_id)}
    print(f"✅ Predicción lista (usuarios: {len(out)})")
    return out

if __name__=="__main__":
    # Exporta dataset.vw desde SQL
    export_to_vw()

    random.seed(42)
    TRAIN_THRESH = {1:40,2:55,3:70}
    train_with_simulation(
        json_path="model_data.json",  
        model_out="model.vw",
        epochs=20,
        thresholds=TRAIN_THRESH,
        noise_mu=0.0,
        noise_sigma=4.0,
        scale=1.0,
        bias=0.0,
        epsilon=0.3,
        save_augmented=False
    )
    preds = predict(json_path="model_data.json", model_path="model.vw", thresholds=TRAIN_THRESH)
    with open("predictions.json","w",encoding="utf-8") as f:
        json.dump({k:{"pmf":[float(x) for x in v["pmf"]],"best_action":v["best_action"], "user_cycle_id":v["user_cycle_id"]} for k,v in preds.items()},
                  f, ensure_ascii=False, indent=2)
    print("Predicciones guardadas en predictions.json")
