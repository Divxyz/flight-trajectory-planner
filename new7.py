import streamlit as st
import pandas as pd
import folium
from streamlit_folium import folium_static
from geopy.distance import geodesic
import networkx as nx

def load_airports_data():
    file_path = 'airports_data.csv'
    airports_df = pd.read_csv(file_path)
    return airports_df

def validate_coordinates(lat, lon):
    if not (-90 <= lat <= 90) or not (-180 <= lon <= 180):
        raise ValueError(f"Invalid coordinates: ({lat}, {lon})")

def get_airport_coordinates(airport_code, airports_df):
    airport_code = airport_code.upper().strip()
    airport = airports_df[airports_df['iata'].str.upper().str.strip() == airport_code]
    
    if airport.empty:
        airport = airports_df[airports_df['icao'].str.upper().str.strip() == airport_code]
    
    if airport.empty:
        airport = airports_df[airports_df['name'].str.contains(airport_code, case=False, na=False)]
    
    if not airport.empty:
        lat = airport.iloc[0]['lat']
        lon = airport.iloc[0]['lon']
        if pd.isna(lat) or pd.isna(lon):
            raise ValueError(f"Invalid coordinates for airport '{airport_code}'")
        validate_coordinates(lat, lon)
        return lat, lon
    else:
        raise ValueError(f"Airport code or name '{airport_code}' not found.")

def get_distance(start_coords, end_coords):
    return geodesic(start_coords, end_coords).km

def compute_fuel_efficiency(distance_km, total_weight_kg):
    wind_speed_kmh = 50  # Fixed wind speed (Hidden from user input)
    base_fuel_rate = 0.05
    weight_factor = 1 + (total_weight_kg / 10000)
    wind_factor = 1 - (wind_speed_kmh / 100.0)
    fuel_consumption = base_fuel_rate * distance_km * wind_factor * weight_factor
    return fuel_consumption

def find_shortest_route_dstar(start_coords, end_coords, waypoints_df, weather_areas, max_waypoints=50):
    if len(waypoints_df) > max_waypoints:
        waypoints_df = waypoints_df.sample(n=max_waypoints, random_state=1)

    waypoints = waypoints_df[['lat', 'lon']].values
    G = nx.Graph()
    G.add_node("start", pos=start_coords)
    G.add_node("end", pos=end_coords)
    for i, (lat, lon) in enumerate(waypoints):
        G.add_node(f"wp_{i}", pos=(lat, lon))
    
    for i, (lat1, lon1) in enumerate(waypoints):
        for j, (lat2, lon2) in enumerate(waypoints):
            if i != j:
                distance = geodesic((lat1, lon1), (lat2, lon2)).km
                G.add_edge(f"wp_{i}", f"wp_{j}", weight=distance)
        G.add_edge("start", f"wp_{i}", weight=geodesic(start_coords, (lat1, lon1)).km)
        G.add_edge(f"wp_{i}", "end", weight=geodesic((lat1, lon1), end_coords).km)
    
    for lat, lon, severity in weather_areas:
        for i, (wp_lat, wp_lon) in enumerate(waypoints):
            if geodesic((lat, lon), (wp_lat, wp_lon)).km < 50:
                G[f"wp_{i}"]["end"]['weight'] *= severity
    
    try:
        path = nx.astar_path(G, "start", "end", heuristic=lambda u, v: get_distance(G.nodes[u]['pos'], G.nodes[v]['pos']))
    except nx.NetworkXNoPath:
        return [], 0
    
    total_distance = 0
    route_coords = []
    for i in range(len(path) - 1):
        node1 = path[i]
        node2 = path[i + 1]
        coord1 = G.nodes[node1]['pos']
        coord2 = G.nodes[node2]['pos']
        route_coords.append(coord1)
        total_distance += geodesic(coord1, coord2).km
    
    route_coords.append(end_coords)
    return route_coords, total_distance

def plot_route_folium(route_coords):
    start_lat, start_lon = route_coords[0]
    route_map = folium.Map(location=[start_lat, start_lon], zoom_start=5)
    folium.Marker([start_lat, start_lon], popup="Start", icon=folium.Icon(color='green')).add_to(route_map)
    
    for lat, lon in route_coords[1:-1]:
        folium.Marker([lat, lon], icon=folium.Icon(color='blue')).add_to(route_map)
    
    end_lat, end_lon = route_coords[-1]
    folium.Marker([end_lat, end_lon], popup="End", icon=folium.Icon(color='red')).add_to(route_map)
    folium.PolyLine(route_coords, color="red", weight=2.5, opacity=1).add_to(route_map)
    folium_static(route_map)

def main():
    st.title("Flight Route Optimization with Weather Considerations")
    airports_df = load_airports_data()
    start_airport = st.text_input("Enter departure airport (IATA, ICAO, or Name):").strip()
    end_airport = st.text_input("Enter arrival airport (IATA, ICAO, or Name):").strip()
    num_passengers = st.number_input("Enter the number of passengers:", min_value=1, step=1)
    avg_luggage_weight = st.number_input("Enter the average luggage weight per passenger (kg):", min_value=0.0, step=0.1)
    avg_person_weight = st.number_input("Enter the average weight per passenger (kg):", min_value=0.0, step=0.1)
    
    if st.button("Calculate Route"):
        try:
            start_coords = get_airport_coordinates(start_airport, airports_df)
            end_coords = get_airport_coordinates(end_airport, airports_df)
            direct_distance = get_distance(start_coords, end_coords)
            base_aircraft_weight = 40000
            total_weight = base_aircraft_weight + num_passengers * (avg_person_weight + avg_luggage_weight)
            direct_route_fuel = compute_fuel_efficiency(direct_distance, total_weight)
            st.write(f"Direct Route Distance: {direct_distance:.2f} km")
            st.write(f"Direct Route Fuel Consumption: {direct_route_fuel:.2f} liters")
            waypoints_df = airports_df[['iata', 'lat', 'lon']].dropna()
            weather_areas = [(51.5074, -0.1278, 2), (40.7128, -74.0060, 3), (35.6895, 139.6917, 1)]
            route_coords, total_distance = find_shortest_route_dstar(start_coords, end_coords, waypoints_df, weather_areas)
            st.write(f"Optimal Route Distance: {total_distance:.2f} km")
            optimal_route_fuel = compute_fuel_efficiency(total_distance, total_weight)
            st.write(f"Optimal Route Fuel Consumption: {optimal_route_fuel:.2f} liters")
            plot_route_folium(route_coords)
        except ValueError as e:
            st.error(str(e))

if __name__ == "__main__":
    main()
