import uuid
from django.contrib.auth.models import User
from django.db import models


class Certificate(models.Model):
    """Off-chain certificate details. Only the id, fingerprint and status go on the blockchain."""
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    student_name = models.CharField(max_length=100)      # synthetic data only
    student_ref = models.CharField(max_length=30)        # synthetic student number
    award_title = models.CharField(max_length=150)
    classification = models.CharField(max_length=50, blank=True)
    award_date = models.DateField()
    version = models.PositiveIntegerField(default=1)
    replaces = models.ForeignKey('self', null=True, blank=True, on_delete=models.PROTECT, related_name='replaced_by_set')
    change_reason = models.CharField(max_length=200, blank=True)
    chain_id = models.CharField(max_length=66, db_index=True, blank=True)   # bytes32 id used on-chain
    pdf = models.FileField(upload_to='certificates/')    # protected storage, not served publicly
    file_hash = models.CharField(max_length=66)          # 0x + SHA-256 of the finished PDF
    tx_hash = models.CharField(max_length=66, blank=True)
    created_by = models.ForeignKey(User, on_delete=models.PROTECT)
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return f"{self.award_title} - {self.student_ref}"
