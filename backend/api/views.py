
import json
import math
import requests

from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

from django.conf import settings
from django.http import JsonResponse
from django.views.decorators.csrf import csrf_exempt


# ============================================================
# CONFIGURATION
# ============================================================

INDIA_TZ = ZoneInfo("Asia/Kolkata")

RISK_ORDER = {
    "Low": 1,
    "Moderate": 2,
    "High": 3,
    "Severe": 4,
    "No Travel": 5,
    "Unknown": 6,
}

CHECKPOINT_INTERVALS = (10, 25, 50)
FORECAST_DAYS = 16
MAX_FORECAST_DIFFERENCE_SECONDS = 1800


# ============================================================
# COMMON HELPERS
# ============================================================

def api_error(message, status=400, details=None):
    payload = {"status": "error", "message": message}

    if details is not None:
        payload["details"] = str(details)[:2000]

    return JsonResponse(payload, status=status)


def home(request):
    return JsonResponse({
        "message": "RouteGuard API is working!",
        "status": "success",
    })


def geocode_location(location):
    if not settings.ORS_API_KEY:
        raise ValueError("Routing API key is not configured.")

    response = requests.get(
        "https://api.heigit.org/pelias/v1/search",
        params={"text": location, "size": 1},
        headers={"Authorization": settings.ORS_API_KEY},
        timeout=20,
    )

    response.raise_for_status()

    features = response.json().get("features", [])

    if not features:
        raise ValueError(f"Location not found: {location}")

    coordinates = features[0].get("geometry", {}).get("coordinates")

    if not isinstance(coordinates, list) or len(coordinates) < 2:
        raise ValueError(f"Invalid coordinates returned for {location}.")

    return [float(coordinates[0]), float(coordinates[1])]


def calculate_distance_miles(point1, point2):
    """Haversine distance for GeoJSON [longitude, latitude] points."""

    lon1, lat1 = map(float, point1[:2])
    lon2, lat2 = map(float, point2[:2])

    radius_miles = 3958.7613

    lat1 = math.radians(lat1)
    lat2 = math.radians(lat2)

    delta_lat = math.radians(float(point2[1]) - float(point1[1]))
    delta_lon = math.radians(float(point2[0]) - float(point1[0]))

    a = (
        math.sin(delta_lat / 2) ** 2
        + math.cos(lat1) * math.cos(lat2)
        * math.sin(delta_lon / 2) ** 2
    )

    a = min(1.0, max(0.0, a))

    return radius_miles * 2 * math.atan2(
        math.sqrt(a),
        math.sqrt(1 - a),
    )


def parse_departure_time(value):
    if not value:
        raise ValueError("Please provide the departure date and time.")

    try:
        departure = datetime.fromisoformat(value)
    except (ValueError, TypeError):
        raise ValueError("Invalid departure date and time.")

    if departure.tzinfo is None:
        return departure.replace(tzinfo=INDIA_TZ)

    return departure.astimezone(INDIA_TZ)


# ============================================================
# CHECKPOINT GENERATION
# ============================================================

def generate_route_checkpoints(
    coordinates,
    interval_miles,
    total_route_distance_miles=None,
):
    if interval_miles not in CHECKPOINT_INTERVALS:
        raise ValueError("Checkpoint interval must be 10, 25, or 50 miles.")

    if not isinstance(coordinates, list) or len(coordinates) < 2:
        raise ValueError("Route must contain at least two coordinates.")

    cumulative = [0.0]

    for index in range(1, len(coordinates)):
        cumulative.append(
            cumulative[-1] + calculate_distance_miles(
                coordinates[index - 1],
                coordinates[index],
            )
        )

    geometry_distance = cumulative[-1]

    if geometry_distance <= 0:
        raise ValueError("Invalid route geometry.")

    if total_route_distance_miles is None:
        total_distance = geometry_distance
    else:
        total_distance = float(total_route_distance_miles)

        if not math.isfinite(total_distance) or total_distance <= 0:
            raise ValueError("Invalid routing-provider distance.")

        scale = total_distance / geometry_distance
        cumulative = [distance * scale for distance in cumulative]

    checkpoints = []
    next_mile = float(interval_miles)

    for index in range(1, len(coordinates)):
        start_distance = cumulative[index - 1]
        end_distance = cumulative[index]
        segment_distance = end_distance - start_distance

        if segment_distance <= 0:
            continue

        while (
            next_mile < total_distance - 1e-7
            and next_mile <= end_distance + 1e-7
        ):
            fraction = (next_mile - start_distance) / segment_distance
            fraction = min(1.0, max(0.0, fraction))

            start = coordinates[index - 1]
            end = coordinates[index]

            lon = float(start[0]) + fraction * (
                float(end[0]) - float(start[0])
            )

            lat = float(start[1]) + fraction * (
                float(end[1]) - float(start[1])
            )

            checkpoints.append({
                "distance_miles": round(next_mile, 2),
                "latitude": lat,
                "longitude": lon,
            })

            next_mile += interval_miles

    destination = coordinates[-1]

    destination_checkpoint = {
        "distance_miles": round(total_distance, 2),
        "latitude": float(destination[1]),
        "longitude": float(destination[0]),
    }

    if checkpoints and math.isclose(
        checkpoints[-1]["distance_miles"],
        total_distance,
        abs_tol=0.01,
    ):
        checkpoints[-1] = destination_checkpoint
    else:
        checkpoints.append(destination_checkpoint)

    return checkpoints


# ============================================================
# WEATHER RISK CLASSIFICATION
# ============================================================

def classify_weather_risk(wind, rain, snowfall, load_weight):

    def classify(value, thresholds):
        for minimum, label in thresholds:
            if value >= minimum:
                return label
        return "Low"

    wind_risk = classify(wind, [
        (55, "No Travel"),
        (45, "Severe"),
        (35, "High"),
        (25, "Moderate"),
    ])

    rain_risk = classify(rain, [
        (1.0000001, "No Travel"),
        (0.50, "Severe"),
        (0.25, "High"),
        (0.10, "Moderate"),
    ])

    snow_risk = classify(snowfall, [
        (3.0000001, "No Travel"),
        (2.0, "Severe"),
        (1.0, "High"),
        (0.5, "Moderate"),
    ])

    # Truck load adjustments
    if wind >= 55:
        wind_risk = "No Travel"
    elif 45 <= wind < 55 and load_weight > 30000:
        wind_risk = "No Travel"
    elif 35 <= wind < 45 and load_weight > 40000:
        wind_risk = "Severe"

    individual = {
        "wind": wind_risk,
        "rain": rain_risk,
        "snowfall": snow_risk,
    }

    overall = max(
        individual.values(),
        key=lambda item: RISK_ORDER[item],
    )

    return {
        "overall_risk": overall,
        "individual_risks": individual,
        "weather": {
            "wind_mph": float(wind),
            "rain_inches": float(rain),
            "snowfall_inches": float(snowfall),
        },
        "load_weight_lb": float(load_weight),
    }


def create_unknown_weather_risk(load_weight):
    return {
        "overall_risk": "Unknown",
        "individual_risks": {
            "wind": "Unknown",
            "rain": "Unknown",
            "snowfall": "Unknown",
        },
        "weather": {
            "wind_mph": None,
            "rain_inches": None,
            "snowfall_inches": None,
        },
        "load_weight_lb": float(load_weight),
    }


# ============================================================
# OPEN-METEO CHECKPOINT WEATHER + 48-HOUR FORECAST
# ============================================================

def get_checkpoint_weather(
    latitude,
    longitude,
    arrival_time,
    departure_time,
    load_weight,
):
    url = "https://api.open-meteo.com/v1/forecast"

    params = {
        "latitude": latitude,
        "longitude": longitude,
        "hourly": "wind_speed_10m,rain,snowfall",
        "wind_speed_unit": "mph",
        "precipitation_unit": "inch",
        "snowfall_unit": "inch",
        "timezone": "Asia/Kolkata",
        "forecast_days": FORECAST_DAYS,
    }

    response = requests.get(url, params=params, timeout=20)
    response.raise_for_status()

    data = response.json()
    hourly = data.get("hourly", {})
    times = hourly.get("time", [])

    if not times:
        return {
            "available": False,
            "reason": "No hourly weather forecast is available.",
            "forecast_time": None,
            "wind_mph": None,
            "rain_inches": None,
            "snowfall_inches": None,
            "hourly_forecast": [],
        }

    forecast_times = [
        datetime.fromisoformat(value).replace(tzinfo=INDIA_TZ)
        for value in times
    ]

    if arrival_time.tzinfo is None:
        arrival_time = arrival_time.replace(tzinfo=INDIA_TZ)
    else:
        arrival_time = arrival_time.astimezone(INDIA_TZ)

    if departure_time.tzinfo is None:
        departure_time = departure_time.replace(tzinfo=INDIA_TZ)
    else:
        departure_time = departure_time.astimezone(INDIA_TZ)

    first_time = forecast_times[0]
    last_time = forecast_times[-1]

    # Build the hourly forecast relative to departure.
    hourly_forecast = []

    for index, forecast_time in enumerate(forecast_times):
        difference_hours = (
            forecast_time - departure_time
        ).total_seconds() / 3600

        if difference_hours < 0 or difference_hours > 48:
            continue

        try:
            wind = hourly["wind_speed_10m"][index]
            rain = hourly["rain"][index]
            snowfall = hourly["snowfall"][index]
        except (KeyError, IndexError, TypeError):
            continue

        hour_offset = round(difference_hours)

        if wind is None or rain is None or snowfall is None:
            hourly_forecast.append({
                "hour_offset": hour_offset,
                "forecast_time": forecast_time.isoformat(),
                "available": False,
                "wind_mph": None,
                "rain_inches": None,
                "snowfall_inches": None,
                "risk_level": "Unknown",
            })
            continue

        wind = float(wind)
        rain = float(rain)
        snowfall = float(snowfall)

        risk = classify_weather_risk(
            wind,
            rain,
            snowfall,
            load_weight,
        )

        hourly_forecast.append({
            "hour_offset": hour_offset,
            "forecast_time": forecast_time.isoformat(),
            "available": True,
            "wind_mph": wind,
            "rain_inches": rain,
            "snowfall_inches": snowfall,
            "risk_level": risk["overall_risk"],
        })

    # Find weather nearest to the estimated truck arrival.
    if arrival_time < first_time or arrival_time > last_time:
        return {
            "available": False,
            "reason": "Estimated arrival is outside available forecast coverage.",
            "forecast_time": None,
            "wind_mph": None,
            "rain_inches": None,
            "snowfall_inches": None,
            "hourly_forecast": hourly_forecast,
        }

    closest_index = min(
        range(len(forecast_times)),
        key=lambda i: abs(
            (forecast_times[i] - arrival_time).total_seconds()
        ),
    )

    forecast_time = forecast_times[closest_index]

    difference = abs(
        (forecast_time - arrival_time).total_seconds()
    )

    if difference > MAX_FORECAST_DIFFERENCE_SECONDS:
        return {
            "available": False,
            "reason": "No sufficiently close hourly forecast is available.",
            "forecast_time": None,
            "wind_mph": None,
            "rain_inches": None,
            "snowfall_inches": None,
            "hourly_forecast": hourly_forecast,
        }

    try:
        wind = hourly["wind_speed_10m"][closest_index]
        rain = hourly["rain"][closest_index]
        snowfall = hourly["snowfall"][closest_index]
    except (KeyError, IndexError, TypeError):
        wind = rain = snowfall = None

    if wind is None or rain is None or snowfall is None:
        return {
            "available": False,
            "reason": "Weather measurements are incomplete for this arrival time.",
            "forecast_time": forecast_time.isoformat(),
            "wind_mph": None,
            "rain_inches": None,
            "snowfall_inches": None,
            "hourly_forecast": hourly_forecast,
        }

    return {
        "available": True,
        "reason": None,
        "forecast_time": forecast_time.isoformat(),
        "wind_mph": float(wind),
        "rain_inches": float(rain),
        "snowfall_inches": float(snowfall),
        "hourly_forecast": hourly_forecast,
    }


# ============================================================
# CHECKPOINT ANALYSIS
# ============================================================

def analyze_route_checkpoints(
    checkpoints,
    departure_time,
    duration_minutes,
    load_weight,
):
    if not checkpoints:
        raise ValueError("No route checkpoints were generated.")

    total_distance = float(checkpoints[-1]["distance_miles"])

    if total_distance <= 0:
        raise ValueError("Invalid route distance.")

    analyzed = []

    for checkpoint in checkpoints:
        progress = checkpoint["distance_miles"] / total_distance

        arrival_time = departure_time + timedelta(
            seconds=duration_minutes * 60 * progress
        )

        weather = get_checkpoint_weather(
            checkpoint["latitude"],
            checkpoint["longitude"],
            arrival_time,
            departure_time,
            load_weight,
        )

        if weather["available"]:
            risk = classify_weather_risk(
                weather["wind_mph"],
                weather["rain_inches"],
                weather["snowfall_inches"],
                load_weight,
            )
        else:
            risk = create_unknown_weather_risk(load_weight)

        analyzed.append({
            **checkpoint,
            "estimated_arrival": arrival_time.isoformat(),
            "weather_available": weather["available"],
            "weather_unavailable_reason": weather.get("reason"),
            "weather": weather,
            "risk": risk,
        })

    return analyzed


# ============================================================
# ROUTE SUMMARY
# ============================================================

def calculate_route_summary(checkpoints, duration_minutes):
    risk_miles = {risk: 0.0 for risk in RISK_ORDER}

    weighted_score = 0.0
    previous_distance = 0.0

    for checkpoint in checkpoints:
        current_distance = float(checkpoint["distance_miles"])

        segment_miles = max(
            0.0,
            current_distance - previous_distance,
        )

        level = checkpoint["risk"]["overall_risk"]

        risk_miles[level] += segment_miles
        weighted_score += RISK_ORDER[level] * segment_miles

        previous_distance = current_distance

    total_distance = sum(risk_miles.values())

    average_risk = (
        weighted_score / total_distance
        if total_distance else 0.0
    )

    unknown_count = sum(
        1 for item in checkpoints if not item["weather_available"]
    )

    return {
        "risk_miles": {
            key: round(value, 2)
            for key, value in risk_miles.items()
        },
        "no_travel_miles": round(risk_miles["No Travel"], 2),
        "severe_miles": round(risk_miles["Severe"], 2),
        "high_miles": round(risk_miles["High"], 2),
        "unknown_miles": round(risk_miles["Unknown"], 2),
        "average_risk_score": round(average_risk, 2),
        "weather_available_checkpoints": len(checkpoints) - unknown_count,
        "weather_unavailable_checkpoints": unknown_count,
        "total_checkpoints": len(checkpoints),
        "duration_minutes": round(duration_minutes, 2),
    }


# ============================================================
# BEST ROUTE RECOMMENDATION
# ============================================================

def recommend_best_route(routes):
    if not routes:
        return None

    ranked = sorted(
        routes,
        key=lambda route: (
            route["risk_summary"]["no_travel_miles"],
            route["risk_summary"]["severe_miles"],
            route["risk_summary"]["high_miles"],
            route["risk_summary"]["unknown_miles"],
            route["risk_summary"]["average_risk_score"],
            route["duration_minutes"],
        ),
    )

    best = ranked[0]
    best["recommended"] = True

    best["recommendation_reason"] = (
        "Ranked by No Travel miles, Severe miles, High-risk miles, "
        "Unknown-weather miles, average risk, then travel time."
    )

    return best["route_id"]


# ============================================================
# ROUTE PLANNING API
# ============================================================

@csrf_exempt
def plan_route(request):
    if request.method != "POST":
        return api_error("Only POST requests are allowed.", 405)

    try:
        data = json.loads(request.body or "{}")

        source = data.get("source")
        destination = data.get("destination")

        if not isinstance(source, str) or not isinstance(destination, str):
            return api_error("Source and destination must be text.")

        source = source.strip()
        destination = destination.strip()

        if not source or not destination:
            return api_error("Please enter both locations.")

        departure_time = parse_departure_time(
            data.get("departure_datetime")
        )

        try:
            load_weight = float(data.get("load_weight"))
        except (TypeError, ValueError):
            return api_error("Please provide a valid truck load weight.")

        if not math.isfinite(load_weight) or load_weight < 0:
            return api_error(
                "Truck load weight must be a valid non-negative number."
            )

        try:
            interval_miles = int(data.get("checkpoint_interval", 25))
        except (TypeError, ValueError):
            return api_error(
                "Checkpoint interval must be 10, 25, or 50 miles."
            )

        if interval_miles not in CHECKPOINT_INTERVALS:
            return api_error(
                "Checkpoint interval must be 10, 25, or 50 miles."
            )

        if not settings.ORS_API_KEY:
            return api_error("Routing API key is not configured.", 500)

        start_coordinates = geocode_location(source)
        end_coordinates = geocode_location(destination)

        routing_url = (
            "https://api.heigit.org/openrouteservice/v2/"
            "directions/driving-hgv/geojson"
        )

        headers = {
            "Authorization": settings.ORS_API_KEY,
            "Content-Type": "application/json",
        }

        route_input = [start_coordinates, end_coordinates]

        payload = {
            "coordinates": route_input,
            "alternative_routes": {
                "target_count": 3,
                "weight_factor": 1.4,
                "share_factor": 0.6,
            },
        }

        response = requests.post(
            routing_url,
            json=payload,
            headers=headers,
            timeout=60,
        )

        fallback_used = False

        if not response.ok:
            try:
                error_data = response.json()
            except ValueError:
                error_data = {}

            error_info = error_data.get("error", {})
            message = error_info.get("message", "")

            is_distance_limit = (
                error_info.get("code") == 2004
                and "100000" in message
            )

            if is_distance_limit:
                response = requests.post(
                    routing_url,
                    json={"coordinates": route_input},
                    headers=headers,
                    timeout=60,
                )
                fallback_used = True

        response.raise_for_status()

        result = response.json()
        features = result.get("features", [])

        routes = []

        for feature in features:
            properties = feature.get("properties", {})
            summary = properties.get("summary", {})
            geometry = feature.get("geometry", {})
            coordinates = geometry.get("coordinates", [])

            distance_m = float(summary.get("distance") or 0)
            duration_s = float(summary.get("duration") or 0)

            if (
                len(coordinates) < 2
                or distance_m <= 0
                or duration_s <= 0
            ):
                continue

            route_distance_miles = distance_m / 1609.344
            duration_minutes = duration_s / 60

            geometry_distance_miles = sum(
                calculate_distance_miles(
                    coordinates[i - 1],
                    coordinates[i],
                )
                for i in range(1, len(coordinates))
            )

            checkpoints = generate_route_checkpoints(
                coordinates,
                interval_miles,
                route_distance_miles,
            )

            analyzed_checkpoints = analyze_route_checkpoints(
                checkpoints,
                departure_time,
                duration_minutes,
                load_weight,
            )

            risk_summary = calculate_route_summary(
                analyzed_checkpoints,
                duration_minutes,
            )

            route_id = len(routes) + 1

            routes.append({
                "route_id": route_id,
                "route_name": f"Route {route_id}",
                "distance_km": round(distance_m / 1000, 2),
                "distance_miles": round(route_distance_miles, 2),
                "geometry_distance_miles": round(
                    geometry_distance_miles, 2
                ),
                "duration_minutes": round(duration_minutes, 2),
                "geometry": geometry,
                "coordinates": coordinates,
                "checkpoint_interval_miles": interval_miles,
                "checkpoints": analyzed_checkpoints,
                "risk_summary": risk_summary,
                "recommended": False,
            })

        if not routes:
            return api_error(
                "No valid routes were returned for these locations.",
                404,
            )

        recommended_route_id = recommend_best_route(routes)

        if fallback_used:
            message = (
                "Long-distance truck route calculated successfully. "
                "The routing provider does not support alternative routes "
                "for journeys exceeding its 100 km alternative-route limit."
            )
        elif len(routes) < 3:
            message = (
                "Route and weather analysis completed. The routing provider "
                f"returned {len(routes)} route option(s) for this journey."
            )
        else:
            message = (
                "Three route options and weather risk analysis "
                "completed successfully."
            )

        return JsonResponse({
            "status": "success",
            "message": message,
            "source": source,
            "destination": destination,
            "departure_datetime": departure_time.isoformat(),
            "load_weight_lb": load_weight,
            "source_coordinates": start_coordinates,
            "destination_coordinates": end_coordinates,
            "number_of_routes": len(routes),
            "alternative_routes_available": len(routes) > 1,
            "fallback_used": fallback_used,
            "checkpoint_interval_miles": interval_miles,
            "recommended_route_id": recommended_route_id,
            "weather_forecast_days": FORECAST_DAYS,
            "routes": routes,
        })

    except json.JSONDecodeError:
        return api_error("Invalid JSON request data.")

    except ValueError as error:
        return api_error(str(error))

    except requests.HTTPError as error:
        status_code = (
            error.response.status_code
            if error.response is not None else 502
        )

        details = (
            error.response.text
            if error.response is not None else str(error)
        )

        print(
            "ROUTEGUARD UPSTREAM HTTP ERROR:",
            status_code,
            details[:2000],
        )

        try:
            error_data = error.response.json()
        except (ValueError, AttributeError):
            error_data = {}

        error_text = str(error_data).lower()

        if (
            "daily api request limit exceeded" in error_text
            or "daily limit" in error_text
        ):
            return api_error(
                "The live routing service has reached its daily request limit. Please try again tomorrow.",
                429,
                {
                    "service": "OpenRouteService",
                    "live_routing": False,
                },
            )

        return api_error(
            "An external API rejected the request.",
            502,
            details,
        )

    except requests.RequestException as error:
        print("ROUTEGUARD API CONNECTION ERROR:", str(error))

        return api_error(
            "Unable to connect to an external API.",
            503,
            error,
        )

    except (
        KeyError,
        IndexError,
        TypeError,
        AttributeError,
    ) as error:
        print("ROUTEGUARD API RESPONSE ERROR:", str(error))

        return api_error(
            "Unexpected data received from an external API.",
            502,
            error,
        )


# ============================================================
# CURRENT WEATHER API
# ============================================================

def weather_api(request):
    city = request.GET.get("city", "").strip()

    if not city:
        return api_error("Please provide a city name.")

    try:
        url = (
            "https://wttr.in/"
            + requests.utils.quote(city)
            + "?format=j1"
        )

        response = requests.get(url, timeout=10)
        response.raise_for_status()

        current = response.json()["current_condition"][0]

        temperature = int(current["temp_C"])
        humidity = int(current["humidity"])
        description = current["weatherDesc"][0]["value"]
        wind = current["windspeedKmph"]

        risk = (
            "High" if temperature >= 38
            else "Medium" if temperature >= 32
            else "Low"
        )

        return JsonResponse({
            "status": "success",
            "city": city,
            "temperature": temperature,
            "humidity": humidity,
            "description": description,
            "wind_speed": wind,
            "risk_level": risk,
        })

    except requests.RequestException as error:
        return api_error(
            "Unable to fetch weather information.",
            503,
            error,
        )

    except (KeyError, IndexError, ValueError, TypeError) as error:
        return api_error(
            "Invalid weather data received.",
            502,
            error,
        )


# ============================================================
# GENERAL RISK ANALYSIS API
# ============================================================

def risk_analysis(request):
    city = request.GET.get("city", "").strip()

    if not city:
        return api_error("Please provide a city name.")

    try:
        url = (
            "https://wttr.in/"
            + requests.utils.quote(city)
            + "?format=j1"
        )

        response = requests.get(url, timeout=10)
        response.raise_for_status()

        current = response.json()["current_condition"][0]

        temperature = int(current["temp_C"])
        humidity = int(current["humidity"])
        wind = int(current["windspeedKmph"])
        rainfall = float(current["precipMM"])

        factors = []
        score = 0

        if temperature >= 38:
            factors.append("Extreme temperature detected")
            score += 3
        elif temperature >= 32:
            factors.append("High temperature")
            score += 1

        if rainfall >= 7:
            factors.append("Heavy rainfall detected")
            score += 3
        elif rainfall >= 2:
            factors.append("Moderate rainfall")
            score += 1

        if wind >= 50:
            factors.append("Strong wind detected")
            score += 3
        elif wind >= 30:
            factors.append("Moderate strong wind")
            score += 1

        if humidity >= 90:
            factors.append("Very high humidity")
            score += 1

        if score >= 4:
            level = "High"
            recommendation = (
                "Avoid unnecessary travel and check local weather alerts."
            )
        elif score >= 2:
            level = "Medium"
            recommendation = (
                "Travel carefully and monitor weather conditions."
            )
        else:
            level = "Low"
            recommendation = (
                "Weather conditions appear relatively suitable for travel."
            )

        if not factors:
            factors.append("No major weather indicators detected.")

        return JsonResponse({
            "status": "success",
            "city": city,
            "temperature": temperature,
            "humidity": humidity,
            "wind_speed": wind,
            "rainfall": rainfall,
            "risk_level": level,
            "risk_factors": factors,
            "recommendation": recommendation,
        })

    except requests.RequestException as error:
        return api_error(
            "Unable to fetch weather information.",
            503,
            error,
        )

    except (KeyError, IndexError, ValueError, TypeError) as error:
        return api_error(
            "Invalid weather data received.",
            502,
            error,
        )


# ============================================================
# INDIVIDUAL CHECKPOINT WEATHER API
# ============================================================

def checkpoint_weather(request):
    latitude = request.GET.get("latitude")
    longitude = request.GET.get("longitude")

    if latitude is None or longitude is None:
        return api_error("Latitude and longitude are required.")

    try:
        latitude = float(latitude)
        longitude = float(longitude)

        if not math.isfinite(latitude) or not -90 <= latitude <= 90:
            raise ValueError("Invalid latitude.")

        if not math.isfinite(longitude) or not -180 <= longitude <= 180:
            raise ValueError("Invalid longitude.")

        response = requests.get(
            "https://api.open-meteo.com/v1/forecast",
            params={
                "latitude": latitude,
                "longitude": longitude,
                "hourly": "wind_speed_10m,rain,snowfall",
                "wind_speed_unit": "mph",
                "precipitation_unit": "inch",
                "snowfall_unit": "inch",
                "timezone": "Asia/Kolkata",
                "forecast_days": FORECAST_DAYS,
            },
            timeout=20,
        )

        response.raise_for_status()
        data = response.json()

        return JsonResponse({
            "status": "success",
            "location": {
                "latitude": latitude,
                "longitude": longitude,
            },
            "units": data.get("hourly_units", {}),
            "hourly": data.get("hourly", {}),
        })

    except ValueError as error:
        return api_error(str(error))

    except requests.RequestException as error:
        return api_error(
            "Unable to fetch Open-Meteo weather data.",
            503,
            error,
        )
