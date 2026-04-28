import streamlit as st
import os
import requests
from datetime import datetime
from dotenv import load_dotenv
# Load environment variables
load_dotenv(override=True)

# Add parent directory to path to allow imports from backend
import sys
sys.path.append(os.path.abspath(os.path.join(os.path.dirname(__file__), '..')))

from backend.ai_engine import generate_itinerary
from backend.auth import login_user, register_user, generate_otp, send_otp_email, store_otp, verify_otp, update_password
from backend.maps import get_route, optimize_route
from backend.db import get_database
from streamlit_folium import st_folium
import streamlit.components.v1 as components
try:
    from roboflow import Roboflow
except ImportError:
    Roboflow = None

st.set_page_config(page_title="TravelGuideAI", layout="wide")

def local_css(file_name):
    file_path = os.path.join(os.path.dirname(__file__), file_name)
    with open(file_path) as f:
        st.markdown(f'<style>{f.read()}</style>', unsafe_allow_html=True)

local_css("style.css")

# Session State Management
if 'page' not in st.session_state:
    st.session_state['page'] = 'login'
if 'logged_in' not in st.session_state:
    st.session_state['logged_in'] = False
if 'username' not in st.session_state:
    st.session_state['username'] = None
if 'email' not in st.session_state:
    st.session_state['email'] = None

def navigate_to(page):
    st.session_state['page'] = page
    st.rerun()

# --- Helper Functions ---

def save_route_to_db(username, route_type, locations, details=""):
    """Save a route to MongoDB for history."""
    try:
        db = get_database()
        if db is None:
            return False
        routes_collection = db["saved_routes"]
        route_data = {
            "username": username,
            "route_type": route_type,
            "locations": locations,
            "details": details,
            "saved_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        }
        routes_collection.insert_one(route_data)
        return True
    except Exception as e:
        print(f"Error saving route: {e}")
        return False

def get_saved_routes(username):
    """Get all saved routes for a user."""
    try:
        db = get_database()
        if db is None:
            return []
        routes_collection = db["saved_routes"]
        routes = list(routes_collection.find({"username": username}).sort("saved_at", -1))
        return routes
    except Exception as e:
        print(f"Error getting routes: {e}")
        return []

def search_famous_places(city_name):
    """Search for famous/tourist places in a city using Nominatim."""
    places = []
    categories = [
        ("tourism", "attraction", "🏛️ Attractions"),
        ("tourism", "museum", "🏛️ Museums"),
        ("historic", "monument", "🗿 Monuments"),
        ("tourism", "viewpoint", "🌄 Viewpoints"),
        ("amenity", "place_of_worship", "🛕 Temples & Worship"),
        ("leisure", "park", "🌳 Parks & Gardens"),
    ]
    headers = {"User-Agent": "TravelGuideAI/1.0"}
    
    for key, value, label in categories:
        try:
            url = "https://nominatim.openstreetmap.org/search"
            params = {
                "q": f"{value} in {city_name}",
                "format": "json",
                "limit": 5,
                "addressdetails": 1
            }
            response = requests.get(url, params=params, headers=headers, timeout=10)
            data = response.json()
            for item in data:
                name = item.get("display_name", "").split(",")[0]
                lat = float(item.get("lat", 0))
                lon = float(item.get("lon", 0))
                if name and lat and lon:
                    places.append({
                        "name": name,
                        "category": label,
                        "lat": lat,
                        "lon": lon,
                        "full_address": item.get("display_name", "")
                    })
        except Exception as e:
            print(f"Error searching {label}: {e}")
            continue
    
    # Remove duplicates by name
    seen = set()
    unique_places = []
    for p in places:
        if p["name"] not in seen:
            seen.add(p["name"])
            unique_places.append(p)
    return unique_places

# --- Pages ---

def login_page():
    st.markdown("<h1 style='text-align: center;'>Login</h1>", unsafe_allow_html=True)
    
    col1, col2, col3 = st.columns([1, 2, 1])
    with col2:
        username = st.text_input("Username", placeholder="e.g., john_doe")
        password = st.text_input("Password", type="password", placeholder="Enter your password")
        
        if st.button("Login", use_container_width=True):
            success, result = login_user(username, password)
            if success:
                st.session_state['logged_in'] = True
                st.session_state['username'] = result['username']
                # Store email safely (handle legacy users who might not have email)
                st.session_state['email'] = result.get('email', 'N/A')
                st.success(f"Welcome back, {result['username']}!")
                navigate_to('home')
            else:
                st.error(result)
        
        st.markdown("---")
        col_reg, col_forgot = st.columns(2)
        with col_reg:
            if st.button("Register", use_container_width=True):
                navigate_to('register')
        with col_forgot:
            if st.button("Forgot Password?", use_container_width=True):
                navigate_to('forgot_password')

def forgot_password_page():
    st.markdown("<h1 style='text-align: center;'>Reset Password</h1>", unsafe_allow_html=True)
    if st.button("Back to Login"):
        navigate_to('login')
        
    # Initialize session state for OTP
    if 'fp_otp_verified' not in st.session_state:
        st.session_state['fp_otp_verified'] = False
    if 'fp_otp_sent' not in st.session_state:
        st.session_state['fp_otp_sent'] = False
    if 'fp_email' not in st.session_state:
        st.session_state['fp_email'] = ""

    col1, col2, col3 = st.columns([1, 2, 1])
    with col2:
        email = st.text_input("Enter your registered email", value=st.session_state['fp_email'], placeholder="e.g., john@example.com")
        
        # Step 1: Send OTP
        if not st.session_state['fp_otp_verified']:
            col_otp1, col_otp2 = st.columns([2, 1])
            with col_otp1:
                otp_input = st.text_input("Enter OTP", key="fp_otp_input")
            with col_otp2:
                st.write("") # Spacer
                st.write("")
                if st.button("Send/Resend OTP", key="fp_send_otp"):
                    if "@" in email and "." in email:
                        otp = generate_otp()
                        if store_otp(email, otp) and send_otp_email(email, otp):
                            st.session_state['fp_otp_sent'] = True
                            st.session_state['fp_email'] = email
                            st.info(f"OTP sent to {email}")
                        else:
                            st.error("Failed to send OTP")
                    else:
                        st.error("Invalid email format")

            if st.session_state['fp_otp_sent']:
                if st.button("Verify OTP", key="fp_verify_otp"):
                    if verify_otp(email, otp_input):
                        st.session_state['fp_otp_verified'] = True
                        st.success("Email verified successfully!")
                        st.rerun()
                    else:
                        st.error("Invalid or expired OTP")
        
        # Step 2: Reset Password
        if st.session_state['fp_otp_verified']:
            st.success(f"Verified email: {email}")
            new_password = st.text_input("New Password", type="password", placeholder="At least 6 characters")
            confirm_password = st.text_input("Confirm New Password", type="password", placeholder="Re-enter your new password")
            
            if st.button("Update Password", type="primary", use_container_width=True):
                if new_password != confirm_password:
                    st.error("Passwords do not match")
                elif len(new_password) < 6:
                    st.error("Password must be at least 6 characters")
                else:
                    success, message = update_password(email, new_password)
                    if success:
                        st.success(message)
                        st.info("Redirecting to login...")
                        st.session_state['fp_otp_verified'] = False
                        st.session_state['fp_otp_sent'] = False
                        st.session_state['fp_email'] = ""
                        navigate_to('login')
                    else:
                        st.error(message)




def register_page():
    st.markdown("<h1 style='text-align: center;'>Register</h1>", unsafe_allow_html=True)
    
    col1, col2, col3 = st.columns([1, 2, 1])
    with col2:
        st.info("📝 **Details required:** Username, Email, Password (min 6 characters)")
        username = st.text_input("Username", placeholder="e.g., john_doe", help="Choose a unique username for your account")
        email = st.text_input("Email", placeholder="e.g., john@example.com", help="Enter a valid email address")
        
        password = st.text_input("Password", type="password", placeholder="At least 6 characters", help="Minimum 6 characters required")
        confirm_password = st.text_input("Confirm Password", type="password", placeholder="Re-enter your password", help="Must match the password above")
        
        if st.button("Register", use_container_width=True):
            if not username:
                st.error("Please enter a username.")
            elif not email or "@" not in email or "." not in email:
                st.error("Please enter a valid email address.")
            elif password != confirm_password:
                st.error("Passwords do not match")
            elif len(password) < 6:
                st.error("Password must be at least 6 characters")
            else:
                with st.spinner("Creating your account..."):
                    success, message = register_user(username, email, password)
                if success:
                    st.success(message)
                    st.info("Please login with your new account.")
                    navigate_to('login')
                else:
                    st.error(f"❌ Registration failed: {message}")
        
        st.markdown("---")
        if st.button("Already have an account? Login", use_container_width=True):
            navigate_to('login')

def saved_routes_page():
    st.markdown("<h1 style='text-align: center;'>📌 My Saved Routes</h1>", unsafe_allow_html=True)
    if st.button("← Back to Home"):
        navigate_to('home')
    
    routes = get_saved_routes(st.session_state['username'])
    
    if not routes:
        st.info("No saved routes yet. Use **Shortest Path** or **Find Route** to create routes — they'll be saved here automatically!")
    else:
        st.success(f"You have **{len(routes)}** saved route(s)")
        
        for i, route in enumerate(routes):
            route_type_icon = "📏" if route.get('route_type') == 'shortest_path' else "📍"
            locations_str = " → ".join(route.get('locations', []))
            
            with st.expander(f"{route_type_icon} {locations_str}  |  🕐 {route.get('saved_at', 'N/A')}", expanded=(i == 0)):
                st.markdown(f"**Type:** {route.get('route_type', 'N/A').replace('_', ' ').title()}")
                st.markdown(f"**Locations:** {locations_str}")
                if route.get('details'):
                    st.markdown(f"**Details:** {route['details']}")
                st.markdown(f"**Saved:** {route.get('saved_at', 'N/A')}")
        
        st.markdown("---")
        if st.button("🗑️ Clear All History", type="secondary"):
            try:
                db = get_database()
                if db:
                    db["saved_routes"].delete_many({"username": st.session_state['username']})
                    st.success("History cleared!")
                    st.rerun()
            except Exception as e:
                st.error(f"Error: {e}")

def explore_page():
    st.markdown("<h1 style='text-align: center;'>🌍 Explore Destinations</h1>", unsafe_allow_html=True)
    if st.button("← Back to Home"):
        navigate_to('home')
    
    col1, col2 = st.columns([2, 1])
    with col1:
        city = st.text_input("🔍 Search a city to discover famous places", placeholder="e.g., Hyderabad, Paris, Tokyo")
    with col2:
        st.write("")
        st.write("")
        search_btn = st.button("Explore", type="primary", use_container_width=True)
    
    if search_btn and city:
        with st.spinner(f"🔍 Discovering famous places in {city}..."):
            places = search_famous_places(city)
        
        if places:
            st.success(f"Found **{len(places)}** famous places in **{city}**!")
            
            # Show map with all places
            import folium
            avg_lat = sum(p['lat'] for p in places) / len(places)
            avg_lon = sum(p['lon'] for p in places) / len(places)
            m = folium.Map(location=[avg_lat, avg_lon], zoom_start=12)
            
            colors = ['red', 'blue', 'green', 'purple', 'orange', 'darkred', 'cadetblue', 'darkgreen']
            for i, place in enumerate(places):
                folium.Marker(
                    location=[place['lat'], place['lon']],
                    popup=f"{place['name']} ({place['category']})",
                    tooltip=place['name'],
                    icon=folium.Icon(color=colors[i % len(colors)], icon='info-sign')
                ).add_to(m)
            
            components.html(m._repr_html_(), height=450)
            
            # Show places as cards
            st.markdown("### 📍 Famous Places")
            
            # Group by category
            categories = {}
            for p in places:
                cat = p['category']
                if cat not in categories:
                    categories[cat] = []
                categories[cat].append(p)
            
            for cat, cat_places in categories.items():
                st.markdown(f"#### {cat}")
                cols = st.columns(min(len(cat_places), 3))
                for j, place in enumerate(cat_places):
                    with cols[j % 3]:
                        st.markdown(f"""
                        <div style='background: rgba(255,255,255,0.05); padding: 15px; border-radius: 12px; 
                                    margin-bottom: 10px; border: 1px solid rgba(255,255,255,0.1);'>
                            <h4 style='margin: 0; color: #ffd700;'>{place['name']}</h4>
                            <p style='font-size: 0.85rem; color: #aaa; margin-top: 5px;'>
                                📍 {place['full_address'][:80]}...
                            </p>
                        </div>
                        """, unsafe_allow_html=True)
        else:
            st.warning(f"No famous places found for '{city}'. Try a different city name.")
    
    elif not city:
        st.markdown("---")
        st.markdown("### 🌟 Popular Destinations to Explore")
        popular = ["Hyderabad", "Delhi", "Mumbai", "Jaipur", "Goa", "Paris", "Tokyo", "New York"]
        cols = st.columns(4)
        for i, dest in enumerate(popular):
            with cols[i % 4]:
                if st.button(f"🌍 {dest}", use_container_width=True, key=f"pop_{dest}"):
                    st.session_state['explore_city'] = dest
                    st.rerun()

def shortest_path_page():
    st.markdown("<h1 style='text-align: center;'>Shortest Path Optimizer</h1>", unsafe_allow_html=True)
    if st.button("← Back to Home"):
        navigate_to('home')
    
    col1, col2 = st.columns([1, 2])
    with col1:
        st.subheader("Add Stops")
        if 'stops' not in st.session_state:
            st.session_state['stops'] = []
        
        new_stop = st.text_input("Enter a location")
        if st.button("Add Stop"):
            if new_stop:
                st.session_state['stops'].append(new_stop)
                st.rerun()

        st.write("### Current Stops:")
        for i, stop in enumerate(st.session_state['stops']):
            st.write(f"{i+1}. {stop}")
        
        if st.button("Clear Stops", type="secondary"):
            st.session_state['stops'] = []
            st.rerun()

    with col2:
        if len(st.session_state['stops']) >= 2:
            if st.button("Optimize Route", type="primary"):
                with st.spinner("Calculating optimal path..."):
                     m, msg = optimize_route(st.session_state['stops'])
                     if m:
                         st.session_state['optimized_map'] = m
                         st.success("Route calculated!")
                         # Auto-save to history
                         saved = save_route_to_db(
                             st.session_state['username'],
                             "shortest_path",
                             st.session_state['stops'],
                             f"Optimized route through {len(st.session_state['stops'])} stops"
                         )
                         if saved:
                             st.info("✅ Route saved to your history!")
                     else:
                         st.error(f"Error: {msg}")
            
            if 'optimized_map' in st.session_state and st.session_state['optimized_map']:
                components.html(st.session_state['optimized_map']._repr_html_(), height=500)
        else:
            st.info("Add at least 2 stops to calculate a route.")

def find_route_page():
    st.markdown("<h1 style='text-align: center;'>Find Route</h1>", unsafe_allow_html=True)
    if st.button("← Back to Home"):
        navigate_to('home')
    
    col1, col2 = st.columns([1, 2])
    with col1:
        start_loc = st.text_input("Start Location", "New York, NY")
        end_loc = st.text_input("End Location", "Boston, MA")
        
        if st.button("Get Directions", type="primary"):
            if start_loc and end_loc:
                with st.spinner("Finding route..."):
                    m, msg = get_route(start_loc, end_loc)
                    if m:
                        st.session_state['route_map'] = m
                        st.success("Route found! Loading map...")
                        # Auto-save to history
                        saved = save_route_to_db(
                            st.session_state['username'],
                            "find_route",
                            [start_loc, end_loc],
                            f"Route from {start_loc} to {end_loc}"
                        )
                        if saved:
                            st.info("✅ Route saved to your history!")
                    else:
                        st.error(f"Error: {msg}")
    
    with col2:
        if 'route_map' in st.session_state and st.session_state['route_map']:
            # st_folium(st.session_state['route_map'], width=800, height=500, key="route_map_display")
            # Fallback to static HTML if widget fails
            components.html(st.session_state['route_map']._repr_html_(), height=500)



def home_page():
    with st.sidebar:
        st.header(f"Welcome, {st.session_state['username']}")
        
        if st.button("Profile"):
            if 'show_profile' not in st.session_state:
                st.session_state['show_profile'] = True
            else:
                st.session_state['show_profile'] = not st.session_state['show_profile']
        
        if st.button("Logout"):
            st.session_state['logged_in'] = False
            st.session_state['username'] = None
            st.session_state['email'] = None
            st.session_state['page'] = 'login'
            st.rerun()

    if st.session_state.get('show_profile', False):
        st.markdown("""
        <div style='background-color: #262730; padding: 20px; border-radius: 10px; margin-bottom: 20px; border: 1px solid #4e4e4e;'>
            <h3>👤 User Profile</h3>
            <p><strong>Username:</strong> {}</p>
            <p><strong>Email:</strong> {}</p>
        </div>
        """.format(st.session_state['username'], st.session_state.get('email', 'N/A')), unsafe_allow_html=True)
    
    st.markdown("<div class='hero-container'> 🌍Explore World</div>", unsafe_allow_html=True)
    st.markdown("<h1 class='hero-title'>TravelGuideAI</h1>", unsafe_allow_html=True)
    st.markdown("<p class='hero-subtitle'>Discover the world with personalized AI-curated itineraries.</p>", unsafe_allow_html=True)
    st.markdown("</div>", unsafe_allow_html=True)

    # Feature Cards Layout
    st.write("")
    
    # Row 1: Core Planning
    col1, col2 = st.columns(2)
    with col1:
        if st.button("🚀 Plan My Trip", use_container_width=True, help="Generate a customized travel itinerary"):
            navigate_to('planner')
    with col2:
        if st.button("📍 Find Route", use_container_width=True, help="Get directions between locations"):
            navigate_to('find_route')

    st.write("") # Spacer

    # Row 2: Additional Tools
    col1, col2, col3, col4 = st.columns(4)
    with col1:
        if st.button("📏 Shortest Path", use_container_width=True):
            navigate_to('shortest_path')
    with col2:
        if st.button(" Saved Routes", use_container_width=True):
            navigate_to('saved')
    with col3:
        if st.button("🌍 Explore", use_container_width=True):
            navigate_to('explore')

def itinerary_page():
    st.markdown(
        "<h1 style='text-align: center;'>Plan Your Journey</h1>",
        unsafe_allow_html=True
    )
    
    if st.button("← Back to Home"):
        navigate_to('home')

    # User Inputs
    col1, col2 = st.columns(2)
    with col1:
        destination = st.text_input("Enter Destination", placeholder="e.g., Kyoto, Paris, Bali")
        days = st.slider("Trip Duration (Days)", 1, 14, 3)
        budget = st.selectbox("Budget", ["Low", "Medium", "High"])

    with col2:
        interests = st.multiselect(
            "Select Interests",
            ["Beach", "Food", "Culture", "Adventure", "Shopping", "Nature", "History", "Relaxation"]
        )

    st.markdown("---")
    
    if st.button("Generate Itinerary", type="primary", use_container_width=True):
        if destination and interests:
            with st.spinner("✈️ AI is crafting your perfect trip..."):
                try:
                    # Call the AI engine to generate the itinerary
                    itinerary = generate_itinerary(destination, days, interests, budget)
                    st.success("Your itinerary is ready!")
                    st.markdown(itinerary)
                except Exception as e:
                    st.error(f"An error occurred: {e}")
        else:
            st.warning("Please fill all required fields to generate your itinerary.")

# --- Main App Control ---

if not st.session_state['logged_in']:
    if st.session_state['page'] == 'register':
        register_page()
    elif st.session_state['page'] == 'forgot_password':
        forgot_password_page()
    else:
        login_page()
else:
    if st.session_state['page'] == 'home':
        home_page()
    elif st.session_state['page'] == 'planner':
        itinerary_page()
    elif st.session_state['page'] == 'saved':
        saved_routes_page()
    elif st.session_state['page'] == 'explore':
        explore_page()
    elif st.session_state['page'] == 'shortest_path':
        shortest_path_page()
    elif st.session_state['page'] == 'find_route':
        find_route_page()
    elif st.session_state['page'] == 'traffic_analysis':
        traffic_analysis_page()
    else:
        home_page()
