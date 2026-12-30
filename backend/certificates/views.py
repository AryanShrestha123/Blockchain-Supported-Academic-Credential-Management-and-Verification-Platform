import hashlib
from django.conf import settings
from django.core.files.base import ContentFile
from django.http import FileResponse, Http404
from rest_framework import serializers, status
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.views import APIView

from .models import Certificate
from .services import chain, pdf, verify as verify_service


class ReplaceInputSerializer(serializers.Serializer):
    student_name = serializers.CharField(max_length=100)
    student_ref = serializers.CharField(max_length=30)
    award_title = serializers.CharField(max_length=150)
    classification = serializers.CharField(max_length=50, required=False, allow_blank=True)
    award_date = serializers.DateField()
    change_reason = serializers.CharField(max_length=200)


class CertificateInputSerializer(serializers.Serializer):
    student_name = serializers.CharField(max_length=100)
    student_ref = serializers.CharField(max_length=30)
    award_title = serializers.CharField(max_length=150)
    classification = serializers.CharField(max_length=50, required=False, allow_blank=True)
    award_date = serializers.DateField()


class CertificateView(APIView):
    """GET: list certificates. POST: issue a certificate (staff only)."""

    def get(self, request):
        items = Certificate.objects.order_by('-created_at')
        return Response([{
            'id': str(c.id), 'student_name': c.student_name, 'student_ref': c.student_ref,
            'award_title': c.award_title, 'created_at': c.created_at,
            'verify_url': f"{settings.FRONTEND_BASE_URL}/verify/{c.id}",
        } for c in items])

    def post(self, request):
        ser = CertificateInputSerializer(data=request.data)
        ser.is_valid(raise_exception=True)
        data = ser.validated_data

        cert = Certificate(**data, created_by=request.user)          # id (UUID) exists BEFORE the PDF
        cert.chain_id = chain.id_to_hex(cert.id)
        verify_url = f"{settings.FRONTEND_BASE_URL}/verify/{cert.id}"
        pdf_bytes = pdf.build_certificate_pdf(cert.id, data, verify_url)   # 1. finish the PDF, QR included
        file_hash = '0x' + hashlib.sha256(pdf_bytes).hexdigest()           # 2. only then fingerprint it

        try:
            tx_hash = chain.register(cert.id, file_hash)                   # 3. register on the contract
        except chain.ChainError as e:
            return Response({'detail': str(e)}, status=status.HTTP_502_BAD_GATEWAY)

        cert.file_hash, cert.tx_hash = file_hash, tx_hash
        cert.pdf.save(f'{cert.id}.pdf', ContentFile(pdf_bytes), save=False)
        cert.save()
        return Response({'id': str(cert.id), 'file_hash': file_hash, 'tx_hash': tx_hash,
                         'verify_url': verify_url}, status=status.HTTP_201_CREATED)


class RevokeView(APIView):
    def post(self, request, cert_id):
        if not Certificate.objects.filter(pk=cert_id).exists():
            raise Http404
        try:
            if chain.get_record(cert_id)['status'] != 'Valid':
                return Response({'detail': 'Only a Valid certificate can be revoked.'}, status=status.HTTP_409_CONFLICT)
            tx_hash = chain.revoke(cert_id)
        except chain.ChainError as e:
            return Response({'detail': str(e)}, status=status.HTTP_502_BAD_GATEWAY)
        return Response({'id': str(cert_id), 'tx_hash': tx_hash, 'status': 'Revoked'})


class ReplaceView(APIView):
    """Issue a corrected certificate. The original stays on record as Replaced and is linked to the new one."""

    def post(self, request, cert_id):
        try:
            old = Certificate.objects.get(pk=cert_id)
        except Certificate.DoesNotExist:
            raise Http404
        ser = ReplaceInputSerializer(data=request.data)
        ser.is_valid(raise_exception=True)
        data = dict(ser.validated_data)
        reason = data.pop('change_reason')
        try:
            if chain.get_record(old.id)['status'] != 'Valid':
                return Response({'detail': 'Only a Valid certificate can be replaced.'}, status=status.HTTP_409_CONFLICT)
        except chain.ChainError as e:
            return Response({'detail': str(e)}, status=status.HTTP_502_BAD_GATEWAY)

        new = Certificate(**data, created_by=request.user, replaces=old, version=old.version + 1, change_reason=reason)
        new.chain_id = chain.id_to_hex(new.id)                              # new version = new UUID
        verify_url = f"{settings.FRONTEND_BASE_URL}/verify/{new.id}"        # new QR code
        pdf_bytes = pdf.build_certificate_pdf(new.id, data, verify_url)     # corrected PDF -> different hash
        file_hash = '0x' + hashlib.sha256(pdf_bytes).hexdigest()
        try:
            tx_hash = chain.replace(old.id, new.id, file_hash)              # links old and new on-chain
        except chain.ChainError as e:
            return Response({'detail': str(e)}, status=status.HTTP_502_BAD_GATEWAY)
        new.file_hash, new.tx_hash = file_hash, tx_hash
        new.pdf.save(f'{new.id}.pdf', ContentFile(pdf_bytes), save=False)
        new.save()
        return Response({'id': str(new.id), 'version': new.version, 'replaces': str(old.id),
                         'file_hash': file_hash, 'tx_hash': tx_hash, 'verify_url': verify_url},
                        status=status.HTTP_201_CREATED)


class HistoryView(APIView):
    """Staff only: full version history of a certificate (the public verifier never shows this)."""

    def get(self, request, cert_id):
        try:
            cert = Certificate.objects.get(pk=cert_id)
        except Certificate.DoesNotExist:
            raise Http404
        while cert.replaces_id:                                  # walk back to the first version
            cert = cert.replaces
        versions = []
        while cert:
            try:
                live = chain.get_record(cert.id)['status']
            except chain.ChainError:
                live = 'Temporarily Unverifiable'
            versions.append({'id': str(cert.id), 'version': cert.version, 'status': live,
                             'award_title': cert.award_title, 'change_reason': cert.change_reason,
                             'created_at': cert.created_at, 'file_hash': cert.file_hash, 'tx_hash': cert.tx_hash})
            cert = cert.replaced_by_set.first()
        return Response(versions)


class PdfDownloadView(APIView):
    """Authenticated download. PDFs are not served from a public folder."""

    def get(self, request, cert_id):
        try:
            cert = Certificate.objects.get(pk=cert_id)
        except Certificate.DoesNotExist:
            raise Http404
        return FileResponse(cert.pdf.open('rb'), content_type='application/pdf')


class VerifyQrView(APIView):
    """Public. QR lookup: current status only."""
    permission_classes = [AllowAny]
    authentication_classes = []

    def get(self, request, cert_id):
        return Response(verify_service.verify(cert_id))


class VerifyFileView(APIView):
    """Public. File verification: recomputes the fingerprint of the uploaded PDF."""
    permission_classes = [AllowAny]
    authentication_classes = []

    def post(self, request, cert_id):
        f = request.FILES.get('file')
        if not f:
            return Response({'detail': 'Upload a PDF in the "file" field.'}, status=400)
        if f.size > settings.MAX_UPLOAD_BYTES:
            return Response({'detail': 'File too large (max 5 MB).'}, status=413)
        data = f.read()
        if not data.startswith(b'%PDF'):
            return Response({'detail': 'Only PDF files are accepted.'}, status=400)
        return Response(verify_service.verify(cert_id, file_bytes=data))
