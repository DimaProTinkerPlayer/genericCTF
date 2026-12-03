from rest_framework import serializers

from .pagination import ScoreboardPagination


class ScoreboardQuerySerializer(serializers.Serializer):
    event = serializers.IntegerField(required=False, min_value=1)
    page = serializers.IntegerField(required=False, min_value=1)
    page_size = serializers.IntegerField(required=False, min_value=1, max_value=ScoreboardPagination.max_page_size)
    format = serializers.CharField(required=False)

    def validate(self, attrs):
        unknown = sorted(set(self.initial_data) - set(self.fields))
        if unknown:
            raise serializers.ValidationError({name: ["Невідомий параметр"] for name in unknown})
        return attrs


class ScoreboardRowSerializer(serializers.Serializer):
    place = serializers.IntegerField()
    user = serializers.SerializerMethodField()
    score = serializers.IntegerField()
    solved = serializers.IntegerField()
    first_bloods = serializers.IntegerField()
    last_solve_at = serializers.DateTimeField()

    def get_user(self, row):
        return {"id": row["user_id"], "username": row["user__username"]}
