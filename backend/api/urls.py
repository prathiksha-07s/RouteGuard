
from django.urls import path
from . import views

urlpatterns = [
    path('', views.home, name='home'),
    path('plan-route/', views.plan_route, name='plan_route'),
    path('weather/', views.weather_api, name='weather'),
    path('risk-analysis/', views.risk_analysis, name='risk_analysis'),
    path('checkpoint-weather/', views.checkpoint_weather, name='checkpoint_weather'),
]
