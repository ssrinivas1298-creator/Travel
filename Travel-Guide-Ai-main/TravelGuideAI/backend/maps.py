import os
import folium
import requests
from dotenv import load_dotenv

load_dotenv(override=True)

def geocode_location(location_name):
    """
    Geocode a location name to (lat, lon) using free Nominatim API.
    """
    try:
        url = "https://nominatim.openstreetmap.org/search"
        params = {
            "q": location_name,
            "format": "json",
            "limit": 1
        }
        headers = {"User-Agent": "TravelGuideAI/1.0"}
        response = requests.get(url, params=params, headers=headers, timeout=10)
        data = response.json()
        
        if data:
            lat = float(data[0]["lat"])
            lon = float(data[0]["lon"])
            return (lat, lon)
    except Exception as e:
        print(f"Geocoding error: {e}")
    return None

def get_route(start, end):
    """
    Get route between start and end (strings) using free OSRM API.
    Returns a Folium map object or None.
    """
    start_coords = geocode_location(start)
    end_coords = geocode_location(end)

    if not start_coords or not end_coords:
        return None, "Could not geocode one or both locations"

    try:
        # OSRM uses lon,lat format
        url = f"http://router.project-osrm.org/route/v1/driving/{start_coords[1]},{start_coords[0]};{end_coords[1]},{end_coords[0]}?overview=full&geometries=geojson"
        response = requests.get(url, timeout=15)
        data = response.json()

        if data.get("code") != "Ok":
            return None, f"Routing failed: {data.get('message', 'Unknown error')}"

        route_geometry = data["routes"][0]["geometry"]
        distance_km = round(data["routes"][0]["distance"] / 1000, 1)
        duration_min = round(data["routes"][0]["duration"] / 60, 1)

        # Create Map
        mid_lat = (start_coords[0] + end_coords[0]) / 2
        mid_lon = (start_coords[1] + end_coords[1]) / 2
        m = folium.Map(location=[mid_lat, mid_lon], zoom_start=6)

        # Add markers
        folium.Marker(
            location=[start_coords[0], start_coords[1]],
            popup=f"Start: {start}",
            icon=folium.Icon(color='green')
        ).add_to(m)
        folium.Marker(
            location=[end_coords[0], end_coords[1]],
            popup=f"End: {end}",
            icon=folium.Icon(color='red')
        ).add_to(m)

        # Add route line
        folium.GeoJson(
            route_geometry,
            name='route',
            style_function=lambda x: {'color': '#FF6B35', 'weight': 5, 'opacity': 0.8}
        ).add_to(m)

        # Add distance/duration info
        folium.Marker(
            location=[mid_lat, mid_lon],
            popup=f"Distance: {distance_km} km | Duration: {duration_min} min",
            icon=folium.Icon(color='blue', icon='info-sign')
        ).add_to(m)

        return m, "Success"
    except Exception as e:
        return None, f"Routing error: {e}"

def optimize_route(locations):
    """
    Route through a list of locations (strings) using free OSRM API.
    Returns a Folium map object or None.
    """
    coords = []
    valid_locations = []
    
    for loc in locations:
        c = geocode_location(loc)
        if c:
            coords.append(c)
            valid_locations.append(loc)
    
    if len(coords) < 2:
        return None, "Need at least 2 valid locations"

    try:
        # Build OSRM trip URL (TSP optimization)
        coords_str = ";".join([f"{c[1]},{c[0]}" for c in coords])
        url = f"http://router.project-osrm.org/trip/v1/driving/{coords_str}?overview=full&geometries=geojson&roundtrip=false&source=first&destination=last"
        response = requests.get(url, timeout=15)
        data = response.json()

        if data.get("code") != "Ok":
            return None, f"Optimization failed: {data.get('message', 'Unknown error')}"

        trip = data["trips"][0]
        route_geometry = trip["geometry"]
        distance_km = round(trip["distance"] / 1000, 1)
        duration_min = round(trip["duration"] / 60, 1)

        m = folium.Map(location=[coords[0][0], coords[0][1]], zoom_start=6)
        
        # Add markers with optimized order
        colors = ['green', 'blue', 'orange', 'purple', 'darkred', 'cadetblue', 'darkgreen', 'darkpurple']
        for i, (coord, name) in enumerate(zip(coords, valid_locations)):
            color = colors[i % len(colors)]
            if i == 0:
                color = 'green'
            elif i == len(coords) - 1:
                color = 'red'
            folium.Marker(
                location=[coord[0], coord[1]],
                popup=f"{i+1}. {name}",
                icon=folium.Icon(color=color)
            ).add_to(m)
            
        # Add route line
        folium.GeoJson(
            route_geometry,
            name='route',
            style_function=lambda x: {'color': '#FF6B35', 'weight': 5, 'opacity': 0.8}
        ).add_to(m)

        # Add summary
        folium.Marker(
            location=[coords[0][0], coords[0][1]],
            popup=f"Total: {distance_km} km | {duration_min} min",
            icon=folium.Icon(color='green', icon='play')
        ).add_to(m)
        
        return m, "Success"

    except Exception as e:
        return None, f"Optimization error: {e}"
