from rest_framework import serializers

from .models import Submission


class FlagSerializer(serializers.Serializer):
    flag = serializers.CharField(max_length=255)


class SubmissionSerializer(serializers.ModelSerializer):
    class Meta:
        model = Submission
        fields = ["id", "is_correct", "created_at"]
