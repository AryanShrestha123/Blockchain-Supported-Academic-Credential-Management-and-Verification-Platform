from django.contrib import admin
from .models import Certificate

@admin.register(Certificate)
class CertificateAdmin(admin.ModelAdmin):
    list_display = ('id', 'student_ref', 'award_title', 'created_at')
    readonly_fields = ('id', 'file_hash', 'tx_hash', 'created_at')
