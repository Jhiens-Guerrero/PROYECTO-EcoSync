"""Pruebas unitarias del algoritmo TSP (escritas ANTES de la implementación: TDD).

Ciclo seguido, verificable en el historial de Git de la rama:

1. ``test:`` se añade este archivo → falla con ``ModuleNotFoundError:
   app.modules.routing.tsp`` (rojo).
2. ``feat:`` se implementa ``app/modules/routing/tsp.py`` → pasa (verde).
3. ``refactor:`` se extrae ``IDistanceProvider`` manteniendo las pruebas en verde.

Ninguna de estas pruebas toca la base de datos ni la red, así que corren con
``pytest tests/unit --no-cov`` en segundos.
"""
import math

import pytest

from app.modules.routing.tsp import (
    GeoPoint,
    HaversineDistanceProvider,
    IDistanceProvider,
    build_distance_matrix,
    estimate_minutes,
    haversine_meters,
    nearest_neighbour_order,
    solve,
    tour_length,
    two_opt,
)

# Depósito municipal declarado en la configuración del proyecto.
DEPOT = GeoPoint(-12.0298, -77.0285, "DEPOSITO")


# ------------------------------------------------------------------ haversine
def test_haversine_of_identical_points_is_zero():
    assert haversine_meters(DEPOT, DEPOT) == pytest.approx(0.0, abs=1e-6)


def test_haversine_is_symmetric():
    other = GeoPoint(-12.0365, -77.0241, "CONT-01")
    assert haversine_meters(DEPOT, other) == pytest.approx(haversine_meters(other, DEPOT))


def test_haversine_matches_known_distance_one_degree_of_latitude():
    """Un grado de latitud son ~111.19 km en una esfera de radio 6 371 km."""
    a = GeoPoint(0.0, 0.0)
    b = GeoPoint(1.0, 0.0)
    assert haversine_meters(a, b) == pytest.approx(111_195.0, rel=0.001)


def test_haversine_distance_between_two_rimac_points_is_plausible():
    """Dos puntos del Rímac separados ~800 m deben dar un valor del mismo orden."""
    a = GeoPoint(-12.0365, -77.0241)
    b = GeoPoint(-12.0392, -77.0289)
    distance = haversine_meters(a, b)
    assert 400.0 < distance < 1200.0


def test_geopoint_rejects_impossible_coordinates():
    with pytest.raises(ValueError):
        GeoPoint(-91.0, 0.0)
    with pytest.raises(ValueError):
        GeoPoint(0.0, 181.0)


# --------------------------------------------------------------------- matriz
def test_distance_matrix_is_square_symmetric_with_zero_diagonal():
    points = [DEPOT, GeoPoint(-12.0365, -77.0241), GeoPoint(-12.0271, -77.0315)]
    matrix = build_distance_matrix(points)

    assert len(matrix) == 3 and all(len(row) == 3 for row in matrix)
    for i in range(3):
        assert matrix[i][i] == pytest.approx(0.0)
        for j in range(3):
            assert matrix[i][j] == pytest.approx(matrix[j][i])


def test_distance_matrix_of_empty_input_is_empty():
    assert build_distance_matrix([]) == []


def test_matrix_uses_the_injected_provider():
    """El algoritmo no debe asumir haversine: depende de la abstracción."""

    class ConstantProvider(IDistanceProvider):
        def matrix(self, points):
            size = len(points)
            return [[0.0 if i == j else 7.0 for j in range(size)] for i in range(size)]

    matrix = build_distance_matrix([DEPOT, DEPOT, DEPOT], ConstantProvider())
    assert matrix[0][1] == 7.0 and matrix[2][2] == 0.0


# --------------------------------------------------------- vecino más cercano
def test_nearest_neighbour_visits_every_node_once_starting_at_depot():
    matrix = [
        [0, 10, 20, 30],
        [10, 0, 5, 25],
        [20, 5, 0, 8],
        [30, 25, 8, 0],
    ]
    order = nearest_neighbour_order(matrix, start_index=0)
    assert order[0] == 0
    assert sorted(order) == [0, 1, 2, 3]
    assert order == [0, 1, 2, 3]  # 0→1(10) →2(5) →3(8)


def test_nearest_neighbour_breaks_ties_by_lowest_index():
    """Empates resueltos de forma determinista: las pruebas no deben ser frágiles."""
    matrix = [
        [0, 5, 5],
        [5, 0, 5],
        [5, 5, 0],
    ]
    assert nearest_neighbour_order(matrix, 0) == [0, 1, 2]


def test_nearest_neighbour_on_single_node():
    assert nearest_neighbour_order([[0.0]], 0) == [0]


def test_nearest_neighbour_rejects_invalid_start():
    with pytest.raises(ValueError):
        nearest_neighbour_order([[0, 1], [1, 0]], start_index=5)


def test_nearest_neighbour_of_empty_matrix():
    assert nearest_neighbour_order([]) == []


# -------------------------------------------------------------- tour y 2-opt
def test_tour_length_closes_the_circuit():
    matrix = [
        [0, 10, 20],
        [10, 0, 15],
        [20, 15, 0],
    ]
    # 0→1 (10) + 1→2 (15) + 2→0 (20) = 45
    assert tour_length([0, 1, 2], matrix) == pytest.approx(45)


def test_tour_length_of_trivial_routes_is_zero():
    assert tour_length([], [[0]]) == 0.0
    assert tour_length([0], [[0]]) == 0.0


def test_two_opt_undoes_a_crossing_and_shortens_the_route():
    """Cuatro esquinas de un cuadrado: el orden cruzado debe corregirse."""
    square = [
        GeoPoint(0.0, 0.0, "A"),
        GeoPoint(0.0, 0.01, "B"),
        GeoPoint(-0.01, 0.01, "C"),
        GeoPoint(-0.01, 0.0, "D"),
    ]
    matrix = build_distance_matrix(square)

    crossed = [0, 2, 1, 3]  # A→C→B→D→A: las diagonales se cruzan
    improved = two_opt(crossed, matrix)

    assert tour_length(improved, matrix) < tour_length(crossed, matrix)
    assert sorted(improved) == [0, 1, 2, 3]
    assert improved[0] == 0  # el depósito sigue siendo el punto de partida


def test_two_opt_leaves_an_optimal_route_untouched():
    square = [
        GeoPoint(0.0, 0.0),
        GeoPoint(0.0, 0.01),
        GeoPoint(-0.01, 0.01),
        GeoPoint(-0.01, 0.0),
    ]
    matrix = build_distance_matrix(square)
    optimal = [0, 1, 2, 3]
    assert two_opt(optimal, matrix) == optimal


def test_two_opt_is_a_noop_below_four_nodes():
    matrix = [[0, 1, 2], [1, 0, 3], [2, 3, 0]]
    assert two_opt([0, 2, 1], matrix) == [0, 2, 1]


# ---------------------------------------------------------------------- solve
def test_solve_requires_at_least_the_depot():
    with pytest.raises(ValueError):
        solve([])


def test_solve_with_only_the_depot_returns_an_empty_route():
    result = solve([DEPOT])
    assert result.order == [0]
    assert result.stops_count == 0
    assert result.total_distance_m == pytest.approx(0.0)


def test_solve_returns_every_container_exactly_once():
    points = [
        DEPOT,
        GeoPoint(-12.0365, -77.0241, "C1"),
        GeoPoint(-12.0392, -77.0289, "C2"),
        GeoPoint(-12.0271, -77.0315, "C3"),
        GeoPoint(-12.0322, -77.0381, "C4"),
    ]
    result = solve(points)

    assert result.order[0] == 0
    assert sorted(result.order) == [0, 1, 2, 3, 4]
    assert result.stops_count == 4
    assert len(result.leg_distances_m) == len(result.order)  # incluye el regreso
    assert result.total_distance_m == pytest.approx(sum(result.leg_distances_m))


def test_solve_is_never_worse_than_the_naive_input_order():
    """La ruta optimizada no puede superar en longitud al orden de entrada."""
    points = [
        DEPOT,
        GeoPoint(-12.0271, -77.0315, "C3"),
        GeoPoint(-12.0365, -77.0241, "C1"),
        GeoPoint(-12.0322, -77.0381, "C4"),
        GeoPoint(-12.0392, -77.0289, "C2"),
    ]
    matrix = build_distance_matrix(points)
    naive = list(range(len(points)))

    assert solve(points).total_distance_m <= tour_length(naive, matrix) + 1e-6


def test_solve_finds_the_optimum_on_a_square():
    """En un cuadrado la ruta óptima recorre el perímetro, no las diagonales."""
    square = [
        GeoPoint(0.0, 0.0, "DEPOT"),
        GeoPoint(-0.01, 0.01, "C2"),
        GeoPoint(0.0, 0.01, "C1"),
        GeoPoint(-0.01, 0.0, "C3"),
    ]
    result = solve(square)
    side = haversine_meters(square[0], square[2])
    assert result.total_distance_m == pytest.approx(4 * side, rel=0.02)


def test_solve_accepts_a_custom_provider():
    class DoubleHaversine(IDistanceProvider):
        def __init__(self):
            self._inner = HaversineDistanceProvider()

        def matrix(self, points):
            return [[v * 2 for v in row] for row in self._inner.matrix(points)]

    points = [DEPOT, GeoPoint(-12.0365, -77.0241), GeoPoint(-12.0271, -77.0315)]
    plain = solve(points).total_distance_m
    doubled = solve(points, DoubleHaversine()).total_distance_m
    assert doubled == pytest.approx(plain * 2)


# ------------------------------------------------------------------- tiempos
def test_estimate_minutes_adds_travel_and_service_time():
    # 10 km a 20 km/h = 30 min de traslado + 3 paradas × 5 min = 45 min
    assert estimate_minutes(10_000, 20.0, 5.0, 3) == pytest.approx(45.0)


def test_estimate_minutes_without_stops_is_only_travel():
    assert estimate_minutes(20_000, 40.0, 5.0, 0) == pytest.approx(30.0)


def test_estimate_minutes_rejects_non_positive_speed():
    with pytest.raises(ValueError):
        estimate_minutes(1000, 0.0, 5.0, 1)


def test_estimate_minutes_treats_negative_stops_as_zero():
    assert estimate_minutes(0.0, 20.0, 5.0, -3) == pytest.approx(0.0)


# ------------------------------------------------------ proveedor haversine
def test_haversine_provider_matches_the_standalone_function():
    points = [DEPOT, GeoPoint(-12.0365, -77.0241)]
    matrix = HaversineDistanceProvider().matrix(points)
    assert matrix[0][1] == pytest.approx(haversine_meters(points[0], points[1]))


def test_distances_are_finite_for_antipodal_points():
    """El clamp interno evita que ``asin`` reciba un valor > 1 por redondeo."""
    distance = haversine_meters(GeoPoint(0.0, 0.0), GeoPoint(0.0, 180.0))
    assert math.isfinite(distance) and distance > 0
