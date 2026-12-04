from django.db import IntegrityError, transaction
from rest_framework import serializers
from rest_framework.validators import UniqueValidator

from accounts.serializers import PublicUserSerializer
from submissions.scoring import FIRST_BLOOD_BONUS

from .models import Category, Challenge
from .pagination import ChallengePagination

DUPLICATE_CATEGORY = "Категорія з такою назвою вже існує."


class CategorySerializer(serializers.ModelSerializer):
    name = serializers.CharField(
        max_length=64,
        validators=[
            UniqueValidator(
                queryset=Category.objects.all(),
                lookup="iexact",
                message=DUPLICATE_CATEGORY,
            )
        ],
    )

    class Meta:
        model = Category
        fields = ["id", "name"]

    def save(self, **kwargs):
        try:
            with transaction.atomic():
                return super().save(**kwargs)
        except IntegrityError:
            raise serializers.ValidationError({"name": [DUPLICATE_CATEGORY]}) from None


class ChallengeSerializer(serializers.ModelSerializer):
    category = serializers.PrimaryKeyRelatedField(queryset=Category.objects.all())
    category_name = serializers.CharField(source="category.name", read_only=True)
    author = PublicUserSerializer(read_only=True)
    flag = serializers.CharField(write_only=True, max_length=255)
    solves = serializers.SerializerMethodField()
    first_blood = serializers.SerializerMethodField()

    class Meta:
        model = Challenge
        fields = [
            "id",
            "title",
            "description",
            "category",
            "category_name",
            "difficulty",
            "points",
            "solves",
            "first_blood",
            "connection_info",
            "status",
            "is_private",
            "author",
            "created_at",
            "flag",
        ]
        read_only_fields = ["status", "created_at"]

    def get_solves(self, challenge):
        return getattr(challenge, "solves", 0)

    def get_first_blood(self, challenge):
        if getattr(challenge, "first_blood_user_id", None) is None:
            return None
        return {
            "user": {"id": challenge.first_blood_user_id, "username": challenge.first_blood_username},
            "solved_at": serializers.DateTimeField().to_representation(challenge.first_blood_at),
            "bonus": FIRST_BLOOD_BONUS,
        }

    def create(self, validated_data):
        raw_flag = validated_data.pop("flag")
        challenge = Challenge(**validated_data)
        challenge.set_flag(raw_flag)
        challenge.save()
        return challenge

    def update(self, instance, validated_data):
        raw_flag = validated_data.pop("flag", None)
        if raw_flag is not None:
            instance.set_flag(raw_flag)
        return super().update(instance, validated_data)


class ChallengeStatusSerializer(serializers.Serializer):
    status = serializers.ChoiceField(choices=Challenge.Status.choices)


ORDERING_FIELDS = ["created_at", "points", "title"]


class ChallengeFilterSerializer(serializers.Serializer):
    search = serializers.CharField(required=False, max_length=100)
    category = serializers.IntegerField(required=False, min_value=1)
    author = serializers.IntegerField(required=False, min_value=1)
    difficulty = serializers.ChoiceField(required=False, choices=Challenge.Difficulty.choices)
    status = serializers.ChoiceField(required=False, choices=Challenge.Status.choices)
    ordering = serializers.ChoiceField(
        required=False,
        choices=[prefix + field for field in ORDERING_FIELDS for prefix in ("", "-")],
    )
    page = serializers.IntegerField(required=False, min_value=1)
    format = serializers.CharField(required=False)
    page_size = serializers.IntegerField(required=False, min_value=1, max_value=ChallengePagination.max_page_size)

    def validate(self, attrs):
        unknown = sorted(set(self.initial_data) - set(self.fields))
        if unknown:
            raise serializers.ValidationError({name: ["Невідомий параметр фільтра."] for name in unknown})
        return attrs
