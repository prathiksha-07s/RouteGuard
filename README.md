# RouteGuard – Intelligent Truck Route Planning & Weather Risk Analysis

## Overview

RouteGuard is a web-based truck route planning system that helps users identify suitable travel routes by considering distance, estimated travel time, and weather conditions.

The application provides multiple route alternatives, weather forecasts at selected checkpoints, and risk analysis to support better journey planning.

## Key Features

- **Route Planning:** Enter starting and destination locations to generate alternative routes.
- **Multiple Route Alternatives:** Compare up to three available routes.
- **Weather Monitoring:** Retrieve weather information using the Open-Meteo API.
- **Weather Checkpoints:** Analyze weather at intervals of 10, 25, or 50 miles.
- **Risk Analysis:** Evaluate wind, rainfall, and snowfall conditions.
- **Load-Based Risk Assessment:** Consider truck load weight during risk evaluation.
- **Safest Route Recommendation:** Compare routes using travel distance and weather risk.
- **Interactive Map:** Visualize routes and weather checkpoint locations.
- **48-Hour Forecast:** Explore upcoming weather conditions using a forecast slider.
- **Weather Heatmap:** View weather conditions along the selected route.

## Technology Stack

| Component | Technology |
|---|---|
| Frontend | React.js, JavaScript, HTML, CSS |
| Build Tool | Vite |
| Backend | Python, Django |
| Routing and Geocoding | Geoapify API |
| Weather Data | Open-Meteo API |
| Database | SQLite |
| Version Control | Git and GitHub |
| Frontend Deployment | Vercel |
| Backend Deployment | Render |

## System Architecture

RouteGuard follows a frontend-backend architecture.

1. The user enters journey details through the React frontend.
2. The frontend sends a request to the Django backend.
3. Geoapify provides location and routing information.
4. The backend identifies weather checkpoints along the route.
5. Open-Meteo provides weather forecast information.
6. The backend evaluates weather risks and compares available routes.
7. The frontend displays route alternatives, maps, forecasts, and risk analysis.

## Project Structure

```text
RouteGuard/
│
├── backend/
│   ├── api/
│   │   └── views.py
│   ├── config/
│   │   └── settings.py
│   ├── manage.py
│   └── requirements.txt
│
├── frontend/
│   ├── src/
│   │   ├── App.jsx
│   │   └── App.css
│   ├── public/
│   ├── package.json
│   └── .env
│
└── README.md
```

## Installation and Setup

### Prerequisites

- Python
- Node.js and npm
- Geoapify API key

### 1. Clone the Repository

```bash
git clone https://github.com/prathiksha-07s/RouteGuard.git
cd RouteGuard
```

### 2. Backend Setup

```bash
cd backend
python -m venv venv
```

Activate the virtual environment on Windows:

```powershell
venv\Scripts\activate
```

Install dependencies:

```bash
pip install -r requirements.txt
```

Create a `.env` file inside the backend folder:

```env
GEOAPIFY_API_KEY=your_geoapify_api_key
```

Run database migrations:

```bash
python manage.py migrate
```

Start the Django server:

```bash
python manage.py runserver
```

Backend URL: `http://127.0.0.1:8000/`

### 3. Frontend Setup

Open another terminal:

```bash
cd frontend
npm install
```

Create a `.env` file inside the frontend folder:

```env
VITE_API_URL=http://127.0.0.1:8000
```

Start the development server:

```bash
npm run dev
```

Frontend URL: `http://localhost:5173/`

## API Endpoints

| Endpoint | Method | Purpose |
|---|---|---|
| `/api/` | GET | Backend health check |
| `/api/plan-route/` | POST | Generate and analyze routes |
| `/api/weather/` | GET | Retrieve weather information |
| `/api/risk-analysis/` | GET | Perform weather risk analysis |
| `/api/checkpoint-weather/` | GET/POST | Retrieve checkpoint weather information |

## Live Deployment

- **Frontend:** https://route-guard-gamma.vercel.app/
- **Backend:** https://routeguard-backend-g336.onrender.com/api/

## Screenshots

### 1. RouteGuard Dashboard
![RouteGuard Dashboard](screenshots/dashboard.png.jpeg)

### 2. Journey Planning
![Journey Planning](screenshots/journey-planning.png.jpeg)

### 3. Route Alternatives
![Route Alternatives](screenshots/route-alternatives.png.jpeg)

### 4. Weather Checkpoints
![Weather Checkpoints](screenshots/weather-checkpoints.png.jpeg)

### 5. Weather Monitoring
![Weather Monitoring](screenshots/weather-monitoring.png.jpeg)

### 6. Risk Analysis
![Risk Analysis](screenshots/risk-analysis.png.jpeg)

## Future Enhancements
- Integration of real-time road condition information.
- Support for additional truck-specific restrictions.
- Improved weather risk prediction models.
- User accounts and saved journeys.
- Mobile-friendly application improvements.

## Disclaimer

RouteGuard provides weather-based risk screening to support journey planning. Its risk classifications are heuristic estimates and should not replace official weather alerts, road regulations, or professional transport safety decisions.

## Author

**Prathiksha S**  
B.Tech – Information Technology  
KPR Institute of Engineering and Technology

GitHub: https://github.com/prathiksha-07s
