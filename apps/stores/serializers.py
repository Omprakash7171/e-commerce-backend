"""
Serializers for Store and StoreMember models.
"""
from django.contrib.auth import get_user_model
from rest_framework import serializers

from .models import Store, StoreConfig, StoreMember

User = get_user_model()


class StoreMemberSerializer(serializers.ModelSerializer):
    """Serializer for reading store members with user details."""

    user_email = serializers.EmailField(source="user.email", read_only=True)
    user_full_name = serializers.CharField(source="user.full_name", read_only=True)

    class Meta:
        model = StoreMember
        fields = [
            "id",
            "user",
            "user_email",
            "user_full_name",
            "role",
            "is_active",
            "joined_at",
        ]
        read_only_fields = ["id", "joined_at"]


class StoreConfigSerializer(serializers.ModelSerializer):
    """Serializer for store configuration key-value pairs."""

    class Meta:
        model = StoreConfig
        fields = ["id", "key", "value", "created_at", "updated_at"]
        read_only_fields = ["id", "created_at", "updated_at"]


class StoreListSerializer(serializers.ModelSerializer):
    """Lightweight serializer for store listing (avoids N+1)."""

    owner_email = serializers.EmailField(source="owner.email", read_only=True)
    member_count = serializers.IntegerField(read_only=True)

    class Meta:
        model = Store
        fields = [
            "id",
            "name",
            "slug",
            "description",
            "logo",
            "owner_email",
            "status",
            "currency",
            "member_count",
            "created_at",
        ]


class StoreDetailSerializer(serializers.ModelSerializer):
    """
    Full serializer for store detail view.
    Includes nested members and configs for the owner/manager.
    """

    owner_email = serializers.EmailField(source="owner.email", read_only=True)
    owner_name = serializers.CharField(source="owner.full_name", read_only=True)
    member_count = serializers.IntegerField(read_only=True)
    members = StoreMemberSerializer(many=True, read_only=True)

    class Meta:
        model = Store
        fields = [
            "id",
            "name",
            "slug",
            "description",
            "logo",
            "domain",
            "email",
            "phone",
            "address",
            "owner",
            "owner_email",
            "owner_name",
            "status",
            "is_active",
            "is_verified",
            "currency",
            "timezone",
            "member_count",
            "members",
            "created_at",
            "updated_at",
        ]
        read_only_fields = [
            "id",
            "owner",
            "status",
            "is_active",
            "is_verified",
            "created_at",
            "updated_at",
        ]


class StoreCreateSerializer(serializers.ModelSerializer):
    """
    Serializer for creating a new store.
    Automatically assigns the requesting user as owner.
    """

    class Meta:
        model = Store
        fields = [
            "name",
            "description",
            "email",
            "phone",
            "address",
            "domain",
            "currency",
            "timezone",
        ]

    def validate_name(self, value: str) -> str:
        if len(value.strip()) < 2:
            raise serializers.ValidationError(
                "Store name must be at least 2 characters."
            )
        return value.strip()

    def validate_currency(self, value: str) -> str:
        # Basic ISO 4217 validation
        value = value.upper().strip()
        if len(value) != 3:
            raise serializers.ValidationError(
                "Currency must be a valid 3-letter ISO 4217 code."
            )
        return value

    def create(self, validated_data: dict) -> Store:
        # Automatically set the owner from the request context
        validated_data["owner"] = self.context["request"].user
        store = Store.objects.create(**validated_data)

        # Automatically add the owner as a StoreMember
        StoreMember.objects.create(
            store=store,
            user=validated_data["owner"],
            role=StoreMember.Role.OWNER,
        )

        return store


class AddMemberSerializer(serializers.Serializer):
    """Serializer for adding a member to a store."""

    email = serializers.EmailField()
    role = serializers.ChoiceField(
        choices=StoreMember.Role.choices,
        default=StoreMember.Role.STAFF,
    )

    def validate_email(self, value: str) -> str:
        try:
            User.objects.get(email=value)
        except User.DoesNotExist as err:
            raise serializers.ValidationError("User with this email does not exist.") from err
        return value

    def validate(self, attrs: dict) -> dict:
        store = self.context["store"]
        email = attrs["email"]

        # Check if user is already a member
        if StoreMember.objects.filter(
            store=store,
            user__email=email,
        ).exists():
            raise serializers.ValidationError(
                {"email": "User is already a member of this store."}
            )

        # Look up the user
        attrs["user"] = User.objects.get(email=email)
        return attrs
