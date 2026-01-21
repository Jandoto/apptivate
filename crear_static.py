import MySQLdb

SQL_UPSERT = """
INSERT INTO model_static (
  user_id,
  gender,
  income,
  current_exercise,
  cm,
  am,
  attitude,
  sn,
  pbc,
  intention,
  need_for_autonomy
)
SELECT
  r.user_id,
  CASE u.gender
    WHEN 'M' THEN 0
    WHEN 'F' THEN 1
    ELSE NULL
  END AS gender,

  -- valores simples (1 pregunta)
  ROUND(MAX(CASE WHEN r.question_id = 14 THEN r.answer END))                                 AS income,
  ROUND(MAX(CASE WHEN r.question_id = 15 THEN r.answer END))                                 AS current_exercise,

  -- promedios por rango de preguntas
  ROUND(AVG(CASE WHEN r.question_id BETWEEN 17 AND 24 THEN r.answer END))                    AS cm,
  ROUND(AVG(CASE WHEN r.question_id BETWEEN 25 AND 31 THEN r.answer END))                    AS am,
  ROUND(AVG(CASE WHEN r.question_id BETWEEN 33 AND 37 THEN r.answer END))                    AS attitude,
  ROUND(AVG(CASE WHEN r.question_id BETWEEN 39 AND 42 THEN r.answer END))                    AS sn,
  ROUND(AVG(CASE WHEN r.question_id BETWEEN 44 AND 47 THEN r.answer END))                    AS pbc,
  ROUND(AVG(CASE WHEN r.question_id BETWEEN 49 AND 51 THEN r.answer END))                    AS intention,
  ROUND(AVG(CASE WHEN r.question_id BETWEEN 56 AND 59 THEN r.answer END))                    AS need_for_autonomy
FROM placement_test_responses r
JOIN users u ON u.user_id = r.user_id
GROUP BY r.user_id, u.gender
ON DUPLICATE KEY UPDATE
  gender              = VALUES(gender),
  income              = VALUES(income),
  current_exercise    = VALUES(current_exercise),
  cm                  = VALUES(cm),
  am                  = VALUES(am),
  attitude            = VALUES(attitude),
  sn                  = VALUES(sn),
  pbc                 = VALUES(pbc),
  intention           = VALUES(intention),
  need_for_autonomy   = VALUES(need_for_autonomy);
"""

def populate_model_static():
    conn = MySQLdb.connect(
        host="127.0.0.1",
        user="root",
        passwd="",           
        db="test2",          
        port=3306,
        autocommit=True
    )
    try:
        with conn.cursor() as cur:
            cur.execute(SQL_UPSERT)
            print("✅ model_static actualizado correctamente")
    finally:
        conn.close()

if __name__ == "__main__":
    populate_model_static()
