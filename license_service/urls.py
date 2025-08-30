"""
URL configuration for license_service project.
This module defines the main URL routing for the license service API using Django Ninja.
"""
from django.contrib import admin
from django.urls import path
from django.http import JsonResponse, HttpResponseRedirect
from licenses.api import api

def root_redirect(request):
    """Redirect root to API documentation"""
    return HttpResponseRedirect('/api/v1/')

urlpatterns = [
    # Root redirect to API
    path('', root_redirect),
    
    # Django admin interface for system administration
    path('admin/', admin.site.urls),
    
    # Django Ninja API endpoints with automatic OpenAPI documentation
    path('api/v1/', api.urls),
]
