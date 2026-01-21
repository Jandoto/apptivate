import MySQLdb
import logging
from collections import defaultdict
from datetime import datetime


DB_CFG = dict(
    host="127.0.0.1",
    user="root",
    passwd="",
    db="test2",
    charset="utf8mb4",
)


def fetchall_dict(cur):
    cols = [d[0] for d in cur.description]
    return [dict(zip(cols, row)) for row in cur.fetchall()]

def parse_dt(x):
    if isinstance(x, datetime): return x
    if x is None: return None
    s = str(x).strip().replace("Z","").replace("T"," ")
    for fmt in ("%Y-%m-%d %H:%M:%S.%f","%Y-%m-%d %H:%M:%S","%Y-%m-%d"):
        try: return datetime.strptime(s, fmt)
        except ValueError: pass
    try: return datetime.fromisoformat(s)
    except Exception: return None

def norm_status(v): return (v or "").strip().lower()

def map_scale(v):
    if v is None: return None
    s = str(v).strip().lower()
    try:
        f = float(s.replace(",", "."))
        if f.is_integer() and int(f) in (1,2,3): return int(f)
    except ValueError: pass
    if s.isdigit(): 
        iv = int(s); return iv if iv in (1,2,3) else None
    if s in ("agitado/a","agitado","agitada"): return 1
    if s == "normal": return 2
    if s == "excelente": return 3
    if s in ("fácil","facil"): return 1
    if s == "aceptable": return 2
    if s in ("difícil","dificil"): return 3
    if s == "depende": return 1
    if s in ("no sé","no se"): return 2
    if s == "definitivamente": return 3
    return None

def avg_int(values):
    vals = [v for v in values if v is not None]
    if not vals: return None
    return int(round(sum(vals) / float(len(vals))))


def migrate_model_cyclic_sessions():
    logging.basicConfig(level=logging.INFO, format="%(levelname)s: %(message)s")
    conn = MySQLdb.connect(autocommit=False, **DB_CFG)
    try:
        with conn.cursor() as cur:
            cur.execute("SET SESSION sql_mode = 'STRICT_TRANS_TABLES';")

            # Mapeo (user_id, routine_id) -> {user_cycle_id,...}
            cur.execute("""
                SELECT uc.user_id, rd.routine_id, rd.user_cycle_id
                FROM routine_days rd
                JOIN user_cycles uc ON uc.user_cycle_id = rd.user_cycle_id
            """)
            ur_to_cycles = defaultdict(set)
            for r in fetchall_dict(cur):
                ur_to_cycles[(r["user_id"], r["routine_id"])].add(r["user_cycle_id"])

            # Cargar training_sessions
            cur.execute("""
                SELECT user_id, routine_id, session_date, total_time, status
                FROM training_sessions
                ORDER BY user_id, routine_id, session_date
            """)
            sess_rows = fetchall_dict(cur)

            ts_grp = defaultdict(lambda: {
                "dates": [],
                "tt_vals": [],
                "completed_days": set(),
                "rows": 0,
            })
            for r in sess_rows:
                key = (r["user_id"], r["routine_id"])
                g = ts_grp[key]
                dt = parse_dt(r.get("session_date"))
                if dt:
                    g["dates"].append(dt)
                    if norm_status(r.get("status")) == "completed":
                        g["completed_days"].add(dt.date())
                if r.get("total_time") is not None:
                    g["tt_vals"].append(r["total_time"])
                g["rows"] += 1


            cur.execute("""
                SELECT user_id, routine_id, feeling, difficulty, intention
                FROM routine_feedback
            """)
            rf_grp = defaultdict(lambda: {"f": [], "d": [], "i": []})
            for r in fetchall_dict(cur):
                key = (r["user_id"], r["routine_id"])
                rf_grp[key]["f"].append(map_scale(r.get("feeling")))
                rf_grp[key]["d"].append(map_scale(r.get("difficulty")))
                rf_grp[key]["i"].append(map_scale(r.get("intention")))


            to_upsert = []
            for (uid, rid), g in ts_grp.items():
                if not g["dates"]:  
                    continue
                days_total     = g["rows"]
                days_completed = len(g["completed_days"])
                total_time     = avg_int(g["tt_vals"])
                session_dt     = max(g["dates"])
                session_date   = session_dt.strftime("%Y-%m-%d %H:%M:%S")

                rf_vals   = rf_grp.get((uid, rid), {"f": [], "d": [], "i": []})
                feeling    = avg_int(rf_vals["f"])
                difficulty = avg_int(rf_vals["d"])
                intention  = avg_int(rf_vals["i"])

                reward = 1 if (days_total and days_completed >= int((days_total + 1) / 2)) else 0
                cycle_ids = sorted(ur_to_cycles.get((uid, rid), []))
                if not cycle_ids:
                    continue
                for ucid in cycle_ids:
                    to_upsert.append((
                        uid, ucid, rid, session_date,
                        days_total, days_completed,
                        total_time, feeling, difficulty, intention, reward
                    ))

            upsert_sql = """
                INSERT INTO model_cyclic_sessions (
                  user_id, user_cycle_id, routine_id, session_date,
                  days_total, days_completed, total_time, feeling, difficulty, intention, reward
                ) VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)
                ON DUPLICATE KEY UPDATE
                  session_date   = VALUES(session_date),
                  days_total     = VALUES(days_total),
                  days_completed = VALUES(days_completed),
                  total_time     = VALUES(total_time),
                  feeling        = VALUES(feeling),
                  difficulty     = VALUES(difficulty),
                  intention      = VALUES(intention),
                  reward         = VALUES(reward)
            """
            if to_upsert:
                cur.executemany(upsert_sql, to_upsert)
                logging.info("Upsert principal: %d filas", len(to_upsert))
            else:
                logging.info("Upsert principal: 0 filas")


            SQL_BACKFILL_INACTIVE = r"""
                INSERT INTO model_cyclic_sessions (
                user_id, user_cycle_id, routine_id, session_date,
                days_total, days_completed, total_time, feeling, difficulty, intention, reward
                )
                SELECT t.user_id, t.user_cycle_id, t.routine_id, t.scheduled_date,
                    NULL, 0, NULL, NULL, NULL, NULL, 0
                FROM (
                /* Para cada ciclo de un usuario totalmente inactivo,
                    tomamos la fecha programada más antigua y, en caso de empate,
                    el routine_id más pequeño. */
                SELECT m.user_id,
                        m.user_cycle_id,
                        MIN(rd2.routine_id) AS routine_id,
                        m.min_sched         AS scheduled_date
                FROM (
                    SELECT uc.user_id,
                        rd.user_cycle_id,
                        MIN(rd.scheduled_date) AS min_sched
                    FROM user_cycles uc
                    JOIN routine_days rd
                    ON rd.user_cycle_id = uc.user_cycle_id
                    WHERE NOT EXISTS (SELECT 1 FROM training_sessions ts WHERE ts.user_id = uc.user_id)
                    AND NOT EXISTS (SELECT 1 FROM routine_feedback rf WHERE rf.user_id = uc.user_id)
                    GROUP BY uc.user_id, rd.user_cycle_id
                ) AS m
                JOIN routine_days rd2
                    ON rd2.user_cycle_id = m.user_cycle_id
                AND rd2.scheduled_date = m.min_sched
                GROUP BY m.user_id, m.user_cycle_id, m.min_sched
                ) AS t
                LEFT JOIN model_cyclic_sessions mcs
                ON mcs.user_id       = t.user_id
                AND mcs.user_cycle_id = t.user_cycle_id
                AND mcs.routine_id    = t.routine_id
                WHERE mcs.id IS NULL;
                """

            cur.execute(SQL_BACKFILL_INACTIVE)
            logging.info("Backfill usuarios inactivos: %d filas", cur.rowcount)

        conn.commit()
        logging.info("✅ Migración + backfill completados.")
    except MySQLdb.Error as e:
        conn.rollback()
        logging.error("❌ MySQL (%s): %s", e.args[0], e.args[1])
        raise
    finally:
        conn.close()

if __name__ == "__main__":
    migrate_model_cyclic_sessions()

