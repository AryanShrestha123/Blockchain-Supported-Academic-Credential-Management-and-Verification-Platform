from django.urls import path
from rest_framework.authtoken.views import obtain_auth_token
from . import views

urlpatterns = [
    path('auth/login/', obtain_auth_token),
    path('certificates/', views.CertificateView.as_view()),
    path('certificates/<uuid:cert_id>/revoke/', views.RevokeView.as_view()),
    path('certificates/<uuid:cert_id>/replace/', views.ReplaceView.as_view()),
    path('certificates/<uuid:cert_id>/history/', views.HistoryView.as_view()),
    path('certificates/<uuid:cert_id>/pdf/', views.PdfDownloadView.as_view()),
    path('verify/<uuid:cert_id>/', views.VerifyQrView.as_view()),
    path('verify/<uuid:cert_id>/file/', views.VerifyFileView.as_view()),
]
