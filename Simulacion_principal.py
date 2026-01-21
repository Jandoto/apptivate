import numpy as np
import pandas as pd
from numpy.linalg import cholesky
from scipy.stats import truncnorm
import random
import unidecode


# FUNCIONES PARA SIMULACIÓN
# Función para aproximar una matriz a semidefinida positiva
def get_near_psd(A):
    C = (A + A.T) / 2
    eigval, eigvec = np.linalg.eigh(C)
    eigval[eigval < 0] = 0
    return eigvec @ np.diag(eigval) @ eigvec.T

# Función para garantizar que la matriz sea positiva definida
def force_positive_definite(matrix, epsilon=1e-6):
    matrix = (matrix + matrix.T) / 2
    min_eig = np.min(np.linalg.eigvalsh(matrix))
    if min_eig < 0:
        matrix += np.eye(matrix.shape[0]) * (-min_eig + epsilon)
    return matrix

# Función para simular una distribución normal multivariante sesgada
def simulate_skewed_mvn(mean, cov, alpha, n_samples):
    d = len(mean)
    L = cholesky(cov)
    z = np.random.randn(n_samples, d)
    u = np.random.randn(n_samples)
    delta = alpha / np.sqrt(1 + np.dot(alpha, alpha))
    skew_component = (u[:, None] > 0).astype(int) * (delta * np.abs(z))
    return mean + z @ L.T + skew_component

# Función para simular variables categóricas con probabilidades
def simular_categorical(opciones, probabilidades, n):
    p = np.array(probabilidades, dtype=float)
    p /= p.sum()
    return np.random.choice(opciones, size=n, p=p)

# Función para simular variables continuas
def simular_continuous(rango, media, n):
    min_val, max_val = map(float, rango.split("-"))
    if media == "N":
        return np.random.uniform(min_val, max_val, size=n).round(2)
    else:
        mu = float(media)
        std = (max_val - min_val) * 0.15
        a, b = (min_val - mu)/std, (max_val - mu)/std
        return truncnorm.rvs(a, b, loc=mu, scale=std, size=n).round(2)

#PARÁMETROS DE SIMULACIÓN PRINCIPAL
mean = np.array([1.7, 4.05, 5.3, 4.25, 5.25, 4.7, 4.5])
cov = np.array([
    [0.16,  -0.03, -0.07, -0.04, -0.07, -0.10, -0.05],
    [-0.03, 0.81,   1.03,  0.64,  0.96,  1.45,  0.44],
    [-0.07, 1.03,   1.69,  0.76,  1.57,  2.38,  1.02],
    [-0.04, 0.64,   0.76,  2.25, -0.38,  1.15,  1.23],
    [-0.07, 0.96,   1.57, -0.38,  1.69,  1.73,  0.82],
    [-0.10, 1.45,   2.38,  1.15,  1.73,  2.56,  1.39],
    [-0.05, 0.44,   1.02,  1.23,  0.82,  1.39,  1.21],
])
alpha = np.random.uniform(-2, 2, size=7)
opciones = [[1,2,3,4,5], [1,2,3,4,5]] + [list(range(1,8))]*5
n_personas = 2000

# Asegura que la matriz sea semidefinida positiva y positiva definida
cov = get_near_psd(cov)
cov = force_positive_definite(cov)

# respuestas continuas y las discretizadas
cont = simulate_skewed_mvn(mean, cov, alpha, n_personas)
resp = np.zeros_like(cont, dtype=int)
for i in range(7):
    mi, ma = min(opciones[i]), max(opciones[i])
    resp[:, i] = np.clip(np.round(cont[:, i]), mi, ma)

df_questions = pd.DataFrame(resp, columns=[f'Pregunta_{i+1}' for i in range(7)])

# SIMULACIÓN DE VARIABLES

variables = {
    "parQ_1":    ("Categorical", ["Yes","No"], [0,100]),
    "parQ_2":    ("Categorical", ["Yes","No"], [0,100]),
    "parQ_3":    ("Categorical", ["Yes","No"], [0,100]),
    "parQ_4":    ("Categorical", ["Yes","No"], [0,100]),
    "parQ_5":    ("Categorical", ["Yes","No"], [0,100]),
    "parQ_6":    ("Categorical", ["Yes","No"], [0,100]),
    "parQ_7":    ("Categorical", ["Yes","No"], [0,100]),
    "athlete":   ("Categorical", ["Yes","No"], [0,100]),
    "age":       ("Continuous", "18-25", "N"),
    "language":  ("Categorical", ["ES","EN","NL"], [100,0,0]),
    "gender":    ("Categorical", ["Male","Female","Other"], [40.9,48.6,10.5]),
    "employment":("Categorical", ["Working full-time","Working part-time","Unemployed","Homemaker/stay at home parent","Other"], [0,9.3,30.2,30.2,30.2]),
    "household_1":("Continuous","1-10",3.1),
    "household_2":("Continuous","1-10",0.55),
    "income":    ("Categorical", ["Low","Medium","High"], [33.3,33.3,33.4]),
    "current_exercise":("Continuous","1-7",2.25),
}

df_extra = pd.DataFrame({})
for var, par in variables.items():
    if par[0] == "Categorical":
        opts, probs = par[1], par[2]
        df_extra[var] = simular_categorical(opts, probs, n_personas)
    else:
        df_extra[var] = simular_continuous(par[1], par[2], n_personas)

df = pd.concat([df_extra, df_questions], axis=1)

#GENERAR DATOS PERSONALES
nombres_mujer = ["Camila","Francisca","Valentina","Javiera","Catalina","Fernanda","Antonia","Daniela",
                 "Sofía","Isidora","Emilia","Martina","Trinidad","Agustina","Amanda","Paula",
                 "Florencia","Renata","Josefa","Constanza","Barbara","Alejandra","Laura","María","Lucía",
                 "Ana","Gabriela","Pilar","Romina","Lorena"]
nombres_hombre = ["Matías","Benjamín","Sebastián","Tomás","Diego","Vicente","Martín","Cristóbal",
                  "Lucas","Ignacio","José","Andrés","Felipe","Joaquín","Emilio","Simón","Agustín",
                  "Pedro","Francisco","Raúl","Carlos","Eduardo","Álvaro","Antonio","Rodrigo",
                  "Héctor","Nicolás","Esteban","Pablo","Bruno"]
apellidos = ["González","Muñoz","Rojas","Díaz","Pérez","Soto","Contreras","Silva","Martínez","Sepúlveda",
             "Morales","Rodríguez","López","Fuentes","Torres","Araya","Reyes","Castillo","Espinoza","Vargas",
             "Romero","Álvarez","Herrera","Flores","Carrasco","Castro","Navarro","Miranda","Ortega","Cortés",
             "Campos","Bravo","Tapia","Salazar","Valenzuela","Riquelme","Zúñiga","Molina","Vergara","Venegas"]
    
# Generador de nombres por genero
def generar_datos_persona(genero):
    if genero == "Male":
        nombre = random.choice(nombres_hombre)
    elif genero == "Female":
        nombre = random.choice(nombres_mujer)
    else:
        nombre = random.choice(nombres_hombre + nombres_mujer)
    ape1, ape2 = random.choice(apellidos), random.choice(apellidos)
    full = f"{nombre} {ape1} {ape2}"
    local = f"{unidecode.unidecode(nombre.lower())}_{unidecode.unidecode(ape1.lower())}"
    email = f"{local}@prueba.cl"
    return full, email, local

datos = [generar_datos_persona(g) for g in df['gender']]
df[['nombre_completo','correo','username']] = pd.DataFrame(datos, index=df.index)


#  todos los valores numéricos continuos a enteros
cols_continuas = [
    "age", "household_1", "household_2", "current_exercise"
]
df[cols_continuas] = df[cols_continuas].round(0).astype(int)

# gender a valores numéricos
df['gender'] = df['gender'].map({'Male': 0, 'Female': 1}).fillna(1).astype(int)

# employment a valores 1 a 4 (los extras a 4)
employment_map = {
    "Working full-time": 1,
    "Working part-time": 2,
    "Unemployed": 3,
    "Homemaker/stay at home parent": 4,
    "Other": 4
}
df['employment'] = df['employment'].map(employment_map).astype(int)

# Mapear income a valores 1, 2, 3
income_map = {
    "Low": 1,
    "Medium": 2,
    "High": 3
}
df['income'] = df['income'].map(income_map).astype(int)


df.to_excel("simulacion_completa.xlsx", index=False)

print("Guardado en 'simulacion_completa.xlsx'")
