
import { useEffect, useMemo, useState } from 'react'

import {
  MapContainer,
  TileLayer,
  Marker,
  Popup,
  Polyline,
  CircleMarker,
  useMap
} from 'react-leaflet'

import 'leaflet/dist/leaflet.css'
import './App.css'

const API = import.meta.env.VITE_API_URL;
console.log("RouteGuard API URL:", API);

const routeColors = ['#2563eb', '#16a34a', '#9333ea']

const riskColors = {
  Low: '#16a34a',
  Moderate: '#eab308',
  High: '#f97316',
  Severe: '#dc2626',
  'No Travel': '#7f1d1d',
  Unknown: '#64748b'
}

function MapAutoFit({ routes }) {
  const map = useMap()

  useEffect(() => {
    const allPoints = routes.flatMap(route =>
      (route.coordinates || []).map(([longitude, latitude]) => [
        latitude,
        longitude
      ])
    )

    if (allPoints.length > 0) {
      map.fitBounds(allPoints, {
        padding: [40, 40],
        maxZoom: 12
      })
    }
  }, [routes, map])

  return null
}

function formatTime(value) {
  if (!value) return 'Unavailable'

  return new Date(value).toLocaleString('en-IN', {
    dateStyle: 'medium',
    timeStyle: 'short'
  })
}

function getCheckpointForecast(checkpoint, hour) {
  const forecasts = checkpoint?.weather?.hourly_forecast || []

  if (!forecasts.length) return null

  return forecasts.reduce((closest, item) => {
    if (!closest) return item

    return Math.abs(item.hour_offset - hour) <
      Math.abs(closest.hour_offset - hour)
      ? item
      : closest
  }, null)
}

function App() {
  const [source, setSource] = useState('')
  const [destination, setDestination] = useState('')
  const [departureDateTime, setDepartureDateTime] = useState('')
  const [loadWeight, setLoadWeight] = useState('')
  const [checkpointInterval, setCheckpointInterval] = useState('25')

  const [routes, setRoutes] = useState([])
  const [selectedRoute, setSelectedRoute] = useState(null)

  const [sourceCoordinates, setSourceCoordinates] = useState(null)
  const [destinationCoordinates, setDestinationCoordinates] = useState(null)

  const [mapVersion, setMapVersion] = useState(0)
  const [forecastHour, setForecastHour] = useState(0)

  const [result, setResult] = useState('')
  const [routeError, setRouteError] = useState('')
  const [loading, setLoading] = useState(false)

  const [weather, setWeather] = useState(null)
  const [weatherError, setWeatherError] = useState('')
  const [weatherLoading, setWeatherLoading] = useState(false)

  const [risk, setRisk] = useState(null)
  const [riskError, setRiskError] = useState('')
  const [riskLoading, setRiskLoading] = useState(false)

  // PLAN ROUTE

  const handlePlanRoute = async () => {
    if (!source.trim() || !destination.trim()) {
      setRouteError('Please enter both starting location and destination.')
      return
    }

    if (!departureDateTime) {
      setRouteError('Please select your departure date and time.')
      return
    }

    if (
      loadWeight === '' ||
      !Number.isFinite(Number(loadWeight)) ||
      Number(loadWeight) <= 0
    ) {
      setRouteError('Please enter a valid truck load weight.')
      return
    }

    setLoading(true)
    setResult('')
    setRouteError('')

    setRoutes([])
    setSelectedRoute(null)
    setSourceCoordinates(null)
    setDestinationCoordinates(null)
    setWeather(null)
    setRisk(null)
    setWeatherError('')
    setRiskError('')
    setForecastHour(0)

    try {
      const response = await fetch(`${API}/api/plan-route/`, {
        method: 'POST',
        headers: {
          'Content-Type': 'application/json'
        },
        body: JSON.stringify({
          source: source.trim(),
          destination: destination.trim(),
          departure_datetime: departureDateTime,
          load_weight: Number(loadWeight),
          checkpoint_interval: Number(checkpointInterval)
        })
      })

      const data = await response.json()

      if (!response.ok) {
        throw new Error(
          `${data.message || 'Route request failed.'}${
            data.details ? ' Details: ' + data.details : ''
          }`
        )
      }

      if (!Array.isArray(data.routes) || data.routes.length === 0) {
        throw new Error('No routes were returned.')
      }

      setRoutes(data.routes)

      const recommended = data.routes.find(
        route => route.route_id === data.recommended_route_id
      )

      setSelectedRoute(
        recommended ? recommended.route_id : data.routes[0].route_id
      )

      setSourceCoordinates(data.source_coordinates)
      setDestinationCoordinates(data.destination_coordinates)

      setMapVersion(previous => previous + 1)

      setResult(data.message || 'Routes calculated successfully!')

    } catch (error) {
      console.error('Route API error:', error)
      setRouteError(error.message || 'Could not connect to the server.')
    } finally {
      setLoading(false)
    }
  }

  // CURRENT WEATHER

  const fetchWeather = async () => {
    const city = destination.trim()

    if (!city) {
      setWeatherError('Please enter a destination first.')
      return
    }

    setWeatherLoading(true)
    setWeatherError('')
    setWeather(null)

    try {
      const response = await fetch(
        `${API}/api/weather/?city=${encodeURIComponent(city)}`
      )

      const data = await response.json()

      if (!response.ok) {
        throw new Error(data.message || 'Weather unavailable.')
      }

      setWeather(data)

    } catch (error) {
      setWeatherError(error.message)
    } finally {
      setWeatherLoading(false)
    }
  }

  // GENERAL RISK ANALYSIS

  const fetchRiskAnalysis = async () => {
    const city = destination.trim()

    if (!city) {
      setRiskError('Please enter a destination first.')
      return
    }

    setRiskLoading(true)
    setRiskError('')
    setRisk(null)

    try {
      const response = await fetch(
        `${API}/api/risk-analysis/?city=${encodeURIComponent(city)}`
      )

      const data = await response.json()

      if (!response.ok) {
        throw new Error(data.message || 'Risk analysis unavailable.')
      }

      setRisk(data)

    } catch (error) {
      setRiskError(error.message)
    } finally {
      setRiskLoading(false)
    }
  }

  // SELECTED ROUTE AND CHECKPOINT FORECAST

  const selectedRouteData = routes.find(
    route => route.route_id === selectedRoute
  )

  const checkpoints = selectedRouteData?.checkpoints || []

  const selectedForecast = useMemo(() => {
    return checkpoints.map(checkpoint => ({
      checkpoint,
      forecast: getCheckpointForecast(checkpoint, forecastHour)
    }))
  }, [checkpoints, forecastHour])

  const forecastSummary = useMemo(() => {
    const summary = {
      Low: 0,
      Moderate: 0,
      High: 0,
      Severe: 0,
      'No Travel': 0,
      Unknown: 0
    }

    selectedForecast.forEach(item => {
      const level = item.forecast?.available
        ? item.forecast.risk_level
        : 'Unknown'

      summary[level] = (summary[level] || 0) + 1
    })

    return summary
  }, [selectedForecast])

  // USER INTERFACE

  return (
    <div className="app">

      {/* SIDEBAR */}

      <aside className="sidebar">
        <h2>🛡 RouteGuard</h2>

        <nav>
          <p className="active">Dashboard</p>
          <p>Plan a Route</p>
          <p>Weather Alerts</p>
          <p>Risk Analysis</p>
          <p>Settings</p>
        </nav>

        <div className="sidebar-bottom">
          <p>Safe journeys start here.</p>
        </div>
      </aside>

      {/* MAIN DASHBOARD */}

      <main className="main">

        <header>
          <div>
            <h1>Route Dashboard</h1>
            <p>Plan smarter. Travel safer.</p>
          </div>

          <span className="status">● System Online</span>
        </header>

        {/* WELCOME */}

        <section className="welcome">
          <h2>Welcome to RouteGuard</h2>
          <p>
            Intelligent truck routing with weather-aware safety analysis.
          </p>
        </section>

        {/* JOURNEY FORM */}

        <section className="route-card">
          <h2>Plan Your Journey</h2>

          <div className="journey-form-grid">

            <div className="form-field">
              <label>Starting Location</label>
              <input
                type="text"
                value={source}
                onChange={e => setSource(e.target.value)}
                placeholder="Enter starting location"
              />
            </div>

            <div className="form-field">
              <label>Destination</label>
              <input
                type="text"
                value={destination}
                onChange={e => setDestination(e.target.value)}
                placeholder="Enter destination"
              />
            </div>

            <div className="form-field">
              <label>Departure Date and Time</label>
              <input
                type="datetime-local"
                value={departureDateTime}
                onChange={e => setDepartureDateTime(e.target.value)}
              />
            </div>

            <div className="form-field">
              <label>Truck Load Weight (lb)</label>
              <input
                type="number"
                min="1"
                step="1"
                value={loadWeight}
                onChange={e => setLoadWeight(e.target.value)}
                placeholder="Enter load weight in pounds"
              />
            </div>

            <div className="form-field full-width">
              <label>Weather Checkpoint Interval</label>
              <select
                value={checkpointInterval}
                onChange={e => setCheckpointInterval(e.target.value)}
              >
                <option value="10">Every 10 miles</option>
                <option value="25">Every 25 miles</option>
                <option value="50">Every 50 miles</option>
              </select>
            </div>

          </div>

          <button
            className="journey-submit"
            onClick={handlePlanRoute}
            disabled={loading}
          >
            {loading ? 'Calculating Routes...' : 'Check Safe Route →'}
          </button>

          {result && (
            <p className="success-message">{result}</p>
          )}

          {routeError && (
            <div className="error-message">
              <strong>Route Error</strong>
              <p>{routeError}</p>
            </div>
          )}

          {routes.length > 0 && (
            <div className="info-card journey-details">
              <h3>Journey Details</h3>

              <p>
                <strong>Route:</strong> {source} → {destination}
              </p>

              <p>
                <strong>Departure:</strong>{' '}
                {departureDateTime.replace('T', ' ')}
              </p>

              <p>
                <strong>Truck Load:</strong>{' '}
                {Number(loadWeight).toLocaleString()} lb
              </p>

              <p>
                <strong>Checkpoint Interval:</strong>{' '}
                {checkpointInterval} miles
              </p>
            </div>
          )}
        </section>

        {/* ROUTE OPTIONS */}

        {routes.length > 0 && (
          <section className="route-card">
            <h2>🚚 Available Truck Routes</h2>
            <p>{source} to {destination}</p>

            <div className="info-grid">
              {routes.map((route, index) => (
                <div
                  className="info-card selectable-card"
                  key={route.route_id}
                  onClick={() => setSelectedRoute(route.route_id)}
                  style={{
                    border: selectedRoute === route.route_id
                      ? `2px solid ${routeColors[index % 3]}`
                      : '1px solid #e2e8f0',
                    background: selectedRoute === route.route_id
                      ? '#f0f7ff'
                      : '#ffffff'
                  }}
                >
                  <h3 style={{ color: routeColors[index % 3] }}>
                    {route.route_name}
                    {route.recommended ? ' ⭐ Recommended' : ''}
                  </h3>

                  <p>
                    <strong>Distance:</strong> {route.distance_km} km
                  </p>

                  <p>
                    <strong>Travel Time:</strong>{' '}
                    {Math.round(route.duration_minutes)} minutes
                  </p>

                  <p>
                    <strong>Severe:</strong>{' '}
                    {route.risk_summary?.severe_miles ?? 0} miles
                  </p>

                  <p>
                    <strong>No Travel:</strong>{' '}
                    {route.risk_summary?.no_travel_miles ?? 0} miles
                  </p>

                  <p>
                    <strong>Average Risk Score:</strong>{' '}
                    {route.risk_summary?.average_risk_score ?? 'N/A'}
                  </p>

                  <p className="select-hint">
                    {selectedRoute === route.route_id
                      ? '✓ Selected Route'
                      : 'Select Route'}
                  </p>
                </div>
              ))}
            </div>
          </section>
        )}

        {/* FORECAST SLIDER */}

        {selectedRouteData && (
          <section className="route-card forecast-card">
            <div className="section-heading">
              <div>
                <h2>⏱ 48-Hour Weather Forecast</h2>
                <p>
                  Explore checkpoint weather and risk changes by forecast hour.
                </p>
              </div>

              <span className="forecast-hour-label">
                +{forecastHour} hours
              </span>
            </div>

            <div className="slider-area">
              <input
                type="range"
                min="0"
                max="48"
                step="1"
                value={forecastHour}
                onChange={e => setForecastHour(Number(e.target.value))}
              />

              <div className="slider-labels">
                <span>Departure</span>
                <span>12 hours</span>
                <span>24 hours</span>
                <span>36 hours</span>
                <span>48 hours</span>
              </div>
            </div>

            <p className="forecast-time">
              Forecast time: {formatTime(
                new Date(
                  new Date(departureDateTime).getTime()
                  + forecastHour * 60 * 60 * 1000
                ).toISOString()
              )}
            </p>

            <div className="risk-legend">
              {Object.entries(riskColors).map(([name, color]) => (
                <span key={name}>
                  <i style={{ background: color }} />
                  {name}
                </span>
              ))}
            </div>

            <div className="forecast-summary">
              {Object.entries(forecastSummary).map(([name, count]) => (
                <div className="forecast-stat" key={name}>
                  <span
                    className="risk-dot"
                    style={{ background: riskColors[name] }}
                  />
                  <strong>{count}</strong>
                  <small>{name}</small>
                </div>
              ))}
            </div>

            <p className="small-note">
              Checkpoint forecast values are matched to the nearest available
              hourly forecast. Unknown means forecast measurements are
              unavailable for that checkpoint and hour.
            </p>
          </section>
        )}

        {/* MAP */}

        <section className="route-card">
          <h2>🗺 Route Map and Weather Heatmap</h2>
          <p>
            Select a route and forecast hour to view checkpoint weather risks.
          </p>

          {routes.length > 0 && (
            <div className="route-legend">
              {routes.map((route, index) => (
                <button
                  key={route.route_id}
                  className={
                    selectedRoute === route.route_id
                      ? 'route-legend-button selected'
                      : 'route-legend-button'
                  }
                  onClick={() => setSelectedRoute(route.route_id)}
                >
                  <i style={{ background: routeColors[index % 3] }} />
                  {route.route_name}
                </button>
              ))}
            </div>
          )}

          <MapContainer
            key={mapVersion}
            center={[
              sourceCoordinates?.[1] || 20.5937,
              sourceCoordinates?.[0] || 78.9629
            ]}
            zoom={5}
            style={{
              height: 430,
              width: '100%',
              borderRadius: 12
            }}
          >
            <TileLayer
              attribution="&copy; OpenStreetMap contributors"
              url="https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png"
            />

            <MapAutoFit routes={routes} />

            {sourceCoordinates && (
              <Marker
                position={[
                  sourceCoordinates[1],
                  sourceCoordinates[0]
                ]}
              >
                <Popup>Starting Location: {source}</Popup>
              </Marker>
            )}

            {destinationCoordinates && (
              <Marker
                position={[
                  destinationCoordinates[1],
                  destinationCoordinates[0]
                ]}
              >
                <Popup>Destination: {destination}</Popup>
              </Marker>
            )}

            {routes.map((route, index) => {
              const positions = (route.coordinates || []).map(
                ([longitude, latitude]) => [latitude, longitude]
              )

              return (
                <Polyline
                  key={`${mapVersion}-${route.route_id}`}
                  positions={positions}
                  pathOptions={{
                    color: routeColors[index % 3],
                    weight: selectedRoute === route.route_id ? 7 : 3,
                    opacity: selectedRoute === route.route_id ? 1 : 0.35
                  }}
                  eventHandlers={{
                    click: () => setSelectedRoute(route.route_id)
                  }}
                />
              )
            })}

            {selectedForecast.map(({ checkpoint, forecast }, index) => {
              const level = forecast?.available
                ? forecast.risk_level
                : 'Unknown'

              const color = riskColors[level] || riskColors.Unknown

              return (
                <CircleMarker
                  key={`checkpoint-${selectedRoute}-${index}-${forecastHour}`}
                  center={[
                    checkpoint.latitude,
                    checkpoint.longitude
                  ]}
                  radius={9}
                  pathOptions={{
                    color: '#ffffff',
                    weight: 2,
                    fillColor: color,
                    fillOpacity: 0.95
                  }}
                >
                  <Popup>
                    <div className="map-popup">
                      <strong>
                        Checkpoint: {checkpoint.distance_miles} miles
                      </strong>

                      <p>Forecast: +{forecastHour} hours</p>
                      <p>Risk: <strong>{level}</strong></p>

                      {forecast?.available ? (
                        <>
                          <p>Wind: {forecast.wind_mph} mph</p>
                          <p>Rain: {forecast.rain_inches} in/hr</p>
                          <p>Snow: {forecast.snowfall_inches} in/hr</p>
                          <p>{formatTime(forecast.forecast_time)}</p>
                        </>
                      ) : (
                        <p>Weather data unavailable for this hour.</p>
                      )}

                      <p>
                        Estimated arrival: {formatTime(
                          checkpoint.estimated_arrival
                        )}
                      </p>
                    </div>
                  </Popup>
                </CircleMarker>
              )
            })}
          </MapContainer>

          {/* SELECTED ROUTE DETAILS */}

          {selectedRouteData && (
            <div className="info-card selected-route-details">
              <h3>Selected: {selectedRouteData.route_name}</h3>

              <p>Distance: {selectedRouteData.distance_km} km</p>

              <p>
                Estimated Travel Time:{' '}
                {Math.round(selectedRouteData.duration_minutes)} minutes
              </p>

              <p>
                Checkpoints: {checkpoints.length}
              </p>

              <p>
                Recommendation:{' '}
                {selectedRouteData.recommendation_reason ||
                  'Route selected for comparison.'}
              </p>
            </div>
          )}
        </section>

        {/* CHECKPOINT WEATHER DETAILS */}

        {selectedRouteData && (
          <section className="route-card">
            <h2>📍 Checkpoint Weather Details</h2>

            <p>
              Weather conditions at each checkpoint for hour +{forecastHour}.
            </p>

            <div className="checkpoint-list">
              {selectedForecast.map(({ checkpoint, forecast }, index) => {
                const level = forecast?.available
                  ? forecast.risk_level
                  : 'Unknown'

                return (
                  <div className="checkpoint-item" key={index}>
                    <div className="checkpoint-top">
                      <div>
                        <strong>
                          Checkpoint {index + 1}
                        </strong>
                        <p>{checkpoint.distance_miles} miles from start</p>
                      </div>

                      <span
                        className="risk-badge"
                        style={{
                          background: riskColors[level],
                          color: '#ffffff'
                        }}
                      >
                        {level}
                      </span>
                    </div>

                    {forecast?.available ? (
                      <div className="checkpoint-weather-grid">
                        <span>💨 Wind: {forecast.wind_mph} mph</span>
                        <span>🌧 Rain: {forecast.rain_inches} in/hr</span>
                        <span>❄ Snow: {forecast.snowfall_inches} in/hr</span>
                      </div>
                    ) : (
                      <p className="small-note">
                        Forecast data unavailable for this checkpoint and hour.
                      </p>
                    )}

                    <p className="small-note">
                      Estimated truck arrival: {formatTime(
                        checkpoint.estimated_arrival
                      )}
                    </p>
                  </div>
                )
              })}
            </div>
          </section>
        )}

        {/* CURRENT WEATHER */}

        <section className="route-card">
          <h2>🌦 Weather Monitoring</h2>

          <p>
            Get the latest current weather information for your destination.
          </p>

          <button onClick={fetchWeather} disabled={weatherLoading}>
            {weatherLoading ? 'Fetching Weather...' : 'Check Live Weather'}
          </button>

          {weatherError && (
            <p className="error-text">{weatherError}</p>
          )}

          {weather && (
            <div className="info-grid weather-grid">
              <div className="info-card">
                <h3>📍 Location</h3>
                <p>{weather.city}</p>
              </div>

              <div className="info-card">
                <h3>🌡 Temperature</h3>
                <p>{weather.temperature}°C</p>
              </div>

              <div className="info-card">
                <h3>💧 Humidity</h3>
                <p>{weather.humidity}%</p>
              </div>

              <div className="info-card">
                <h3>☁ Condition</h3>
                <p>{weather.description}</p>
              </div>

              <div className="info-card">
                <h3>💨 Wind Speed</h3>
                <p>{weather.wind_speed} km/h</p>
              </div>

              <div className="info-card">
                <h3>⚠ Weather Risk</h3>
                <p>{weather.risk_level}</p>
              </div>
            </div>
          )}
        </section>

        {/* RISK ANALYSIS */}

        <section className="route-card">
          <h2>⚠ Route Risk Analysis</h2>

          <p>
            Analyze current weather conditions and identify possible
            environmental hazards at your destination.
          </p>

          <button
            onClick={fetchRiskAnalysis}
            disabled={riskLoading}
          >
            {riskLoading ? 'Analyzing Risk...' : 'Analyze Travel Risk'}
          </button>

          {riskError && (
            <p className="error-text">{riskError}</p>
          )}

          {risk && (
            <div className="risk-results">
              <div className="info-grid">
                <div className="info-card">
                  <h3>📍 Location</h3>
                  <p>{risk.city}</p>
                </div>

                <div className="info-card">
                  <h3>🌡 Temperature</h3>
                  <p>{risk.temperature}°C</p>
                </div>

                <div className="info-card">
                  <h3>💧 Humidity</h3>
                  <p>{risk.humidity}%</p>
                </div>

                <div className="info-card">
                  <h3>💨 Wind Speed</h3>
                  <p>{risk.wind_speed} km/h</p>
                </div>

                <div className="info-card">
                  <h3>🌧 Rainfall</h3>
                  <p>{risk.rainfall} mm</p>
                </div>

                <div className="info-card">
                  <h3>⚠ Overall Risk</h3>
                  <p
                    style={{
                      fontWeight: 'bold',
                      color: risk.risk_level === 'High'
                        ? '#dc2626'
                        : risk.risk_level === 'Medium'
                          ? '#d97706'
                          : '#16a34a'
                    }}
                  >
                    {risk.risk_level}
                  </p>
                </div>
              </div>

              <div className="info-card">
                <h3>Risk Factors</h3>
                <ul>
                  {(risk.risk_factors || []).map((factor, index) => (
                    <li key={index}>{factor}</li>
                  ))}
                </ul>
              </div>

              <div className="info-card">
                <h3>🛡 Safety Recommendation</h3>
                <p>{risk.recommendation}</p>
              </div>

              <p className="small-note">
                This is a basic current-weather estimate, not an official
                emergency warning or full route forecast.
              </p>
            </div>
          )}
        </section>

        {/* DASHBOARD CARDS */}

        <section className="info-grid">
          <div className="info-card">
            <h3>Weather Monitoring</h3>
            <p>Monitor current weather conditions.</p>
          </div>

          <div className="info-card">
            <h3>Route Risk Analysis</h3>
            <p>Identify potential environmental hazards.</p>
          </div>

          <div className="info-card">
            <h3>Safety Alerts</h3>
            <p>Stay informed about possible travel risks.</p>
          </div>
        </section>

        <footer className="footer">
          RouteGuard · Weather-Aware Truck Routing System
        </footer>

      </main>
    </div>
  )
}

export default App
