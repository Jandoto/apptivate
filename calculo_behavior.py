import pandas as pd
import numpy as np

# ======= CARGAR ARCHIVO BASE =======
df = pd.read_excel("simulacion_completa.xlsx")

# ======= CREACIÓN DE 'action' =======
np.random.seed(42)
df['action'] = np.random.choice([1, 2, 3], size=len(df))

# ======= VARIABLES USADAS =======
E2 = df['Pregunta_1']
F2 = df['Pregunta_2']
G2 = df['Pregunta_3']
H2 = df['Pregunta_4']
I2 = df['Pregunta_5']
J2 = df['Pregunta_6']
K2 = df['Pregunta_7']
gender = df['gender']
income = df['income']
exercise = df['current_exercise']
action = df['action']


# ======= CÁLCULO DEL SCORE  ======= 
#base_part = (
#    p1 * -0.1 + p2 * 0.6 + p3 * 1.0 + p4 * 0.4 + p5 * 1.1 + p6 * 2.6 + p7 * 0.6
#)
#multiplicative_part = (
#  1 + 0.2 * income - 1.1 * action + 0.3 * exercise * action + 0.2 * gender - 0.2 * (3 - action)
#)
#additional_bonus = 0.2 * income * action + 0.1 * exercise + (3 - action) * (p6 + p7) * 0.5 + 0.1 * action*action * (p6 + p7)

#score = base_part + base_part * multiplicative_part + additional_bonus

score = (
    (E2 * -0.1 + F2 * 0.6 + G2 * 1 + H2 * 0.4 + I2 * 1.1 + J2 * 2.6 + K2 * 0.6)
    * (1.2 - 0.1 * gender + 0.2 * income + 0.3 * exercise - action * 0.1)
    + 0.1 * income + 0.1 * exercise + action * 0.1 * (J2 + K2)
)

df['score'] = score
#threshold_1 = df['score'].quantile(0.5) 
#threshold_2 = df['score'].quantile(0.5)
#threshold_3 = df['score'].quantile(0.5)

# ======= BEHAVIOR =======
thresholds = np.select(
    [action == 1, action == 2, action == 3],
    [70, 73 , 75], 
    default=60
)

df['behavior'] = (score >= thresholds).astype(int)


# ======= PORCENTAJE DE ÉXITO POR ACTION =======
print("\nPorcentaje de éxito por acción:")
for a in [1, 2, 3]:
    total = df[df['action'] == a].shape[0]
    exitosos = df[(df['action'] == a) & (df['behavior'] == 1)].shape[0]
    porcentaje = 100 * exitosos / total if total > 0 else 0
    print(f"  Acción {a}: {porcentaje:.2f}% éxito ({exitosos}/{total})")

# ======= GUARDAR RESULTADO FINAL =======
df.to_excel("simulacion_completa_behavior.xlsx", index=False)