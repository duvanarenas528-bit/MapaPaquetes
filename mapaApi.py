import requests
import time
import pulp

def coordenadas(lugar):
    """Busca las coordenadas de una ciudad o dirección."""
    url = f"https://nominatim.openstreetmap.org/search?format=json&q={lugar}"
    headers = {"User-Agent": "AppRutas (duvantibaquira@example.com)"}
    r = requests.get(url, headers=headers)
    if r.status_code == 200 and r.text.strip():
        data = r.json()
        if data:
            lat = float(data[0]['lat'])
            lon = float(data[0]['lon'])
            return lat, lon
    print(f"No se encontraron coordenadas para '{lugar}'")
    return None


def matriz_distancia(lugares):
    """Crea una matriz de distancias entre todos los lugares usando OSRM."""
    print("Obteniendo coordenadas...")
    coords = []
    for l in lugares:
        c = coordenadas(l)
        if c is None:
            print(f" No se pudo ubicar: {l}")
            return None
        coords.append(c)
        time.sleep(1)

    print("Calculando distancias con OSRM...")
    coords_txt = ';'.join(f"{lon},{lat}" for lat, lon in coords)
    url = f"http://router.project-osrm.org/table/v1/driving/{coords_txt}?annotations=distance"

    try:
        r = requests.get(url, timeout=30)
        if r.status_code != 200:
            print("Error en la solicitud, usando modo manual.")
            return matriz_manual(coords)

        data = r.json()
        if "distances" not in data or data["distances"] is None:
            print("OSRM no devolvió matriz válida, usando modo manual.")
            return matriz_manual(coords)

        matriz = [[(d or 1_000_000) / 1000 for d in fila] for fila in data["distances"]]
        print("Matriz lista.")
        return matriz

    except Exception as e:
        print(f"Error al obtener matriz: {e}")
        return matriz_manual(coords)


def matriz_manual(coords):

    print("Generando matriz de forma individual...")
    n = len(coords)
    matriz = [[0.0] * n for _ in range(n)]
    for i in range(n):
        for j in range(n):
            if i == j:
                continue
            url = f"http://router.project-osrm.org/route/v1/driving/{coords[i][1]},{coords[i][0]};{coords[j][1]},{coords[j][0]}?overview=false"
            try:
                r = requests.get(url, timeout=15)
                if r.status_code == 200:
                    data = r.json()
                    if "routes" in data and data["routes"]:
                        matriz[i][j] = data["routes"][0]["distance"] / 1000
                    else:
                        matriz[i][j] = 1_000_000
                else:
                    matriz[i][j] = 1_000_000
            except:
                matriz[i][j] = 1_000_000
            time.sleep(0.5)
    print("✅ Matriz generada manualmente.")
    return matriz


def optimizar(lugares, demanda, capacidad, vehiculos):
    n = len(lugares) - 1
    dist = matriz_distancia(lugares)
    if dist is None:
        return None

    dist = [[min(d, 1_000_000) for d in fila] for fila in dist]
    nodos = list(range(n + 1))
    K = vehiculos
    Q = capacidad

    modelo = pulp.LpProblem("RutasEntrega", pulp.LpMinimize)


    x = pulp.LpVariable.dicts("x", ((i, j, k) for i in nodos for j in nodos for k in range(K)), cat='Binary')
    u = pulp.LpVariable.dicts("u", ((i, k) for i in range(1, n + 1) for k in range(K)), lowBound=0, upBound=Q, cat='Continuous')

    
    for i in nodos:
        for k in range(K):
            modelo += x[(i, i, k)] == 0

    
    modelo += pulp.lpSum(dist[i][j] * x[(i, j, k)] for i in nodos for j in nodos for k in range(K) if i != j)


    for i in range(1, n + 1):
        modelo += pulp.lpSum(x[(i, j, k)] for j in nodos if j != i for k in range(K)) == 1
        modelo += pulp.lpSum(x[(j, i, k)] for j in nodos if j != i for k in range(K)) == 1

    
    for k in range(K):
        modelo += pulp.lpSum(x[(0, j, k)] for j in range(1, n + 1)) <= 1
        modelo += pulp.lpSum(x[(i, 0, k)] for i in range(1, n + 1)) <= 1
        modelo += pulp.lpSum(x[(0, j, k)] for j in range(1, n + 1)) == pulp.lpSum(x[(i, 0, k)] for i in range(1, n + 1))

    for k in range(K):
        for i in range(1, n + 1):
            for j in range(1, n + 1):
                if i != j:
                    modelo += u[(i, k)] - u[(j, k)] + Q * x[(i, j, k)] <= Q - demanda[j]
            modelo += demanda[i] <= u[(i, k)]

    modelo.solve(pulp.PULP_CBC_CMD(msg=0, timeLimit=60))
    estado = pulp.LpStatus[modelo.status]
    if estado != 'Optimal':
        print(f"⚠️ No se encontró solución óptima ({estado})")
        return None

 
    rutas = {k: [] for k in range(K)}
    for k in range(K):
        for i in nodos:
            for j in nodos:
                if i != j and pulp.value(x[(i, j, k)]) > 0.5:
                    rutas[k].append((i, j))

    total = pulp.value(modelo.objective)
    return rutas, total


def mostrar_rutas(rutas, lugares, total):
    """Imprime las rutas finales."""
    print("\n🛣️ RESULTADOS DE RUTAS:")
    for k, tramos in rutas.items():
        if not tramos:
            continue
        print(f"\nVehículo {k + 1}:")
        secuencia = [0]
        actual = 0
        visitados = set()
        while True:
            siguiente = next(((i, j) for i, j in tramos if i == actual and j not in visitados), (None, None))[1]
            if siguiente is None or siguiente == 0:
                break
            secuencia.append(siguiente)
            visitados.add(siguiente)
            actual = siguiente
        secuencia.append(0)
        print(" → ".join(lugares[i] for i in secuencia))

    print(f"Distancia total recorrida: {total:.2f} km")

print("OPTIMIZADOR DE RUTAS PARA REPARTO \n")
almacen = input("Direccin del almacén: ").strip()
clientes = int(input("Número de destins: "))

lugares = [almacen] + [input(f" Dirección del cliente {i + 1}: ").strip() for i in range(clientes)]
demanda = [0] + [int(input(f"Demanda del cliente {i + 1} (paquetes): ")) for i in range(clientes)]
capacidad = int(input("Capacida máxima de cada vehículo: "))
vehiculos = int(input("Número de vehícul dispnibles: "))

resultado = optimizar(lugares, demanda, capacidad, vehiculos)

if resultado:
    rutas, total = resultado
    mostrar_rutas(rutas, lugares, total)
else:
    print("❌ No se pudo calcular una solución válida.")
