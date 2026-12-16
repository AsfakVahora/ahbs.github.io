from rest_framework_simplejwt.authentication import JWTAuthentication
from rest_framework_simplejwt.serializers import TokenObtainPairSerializer, TokenRefreshSerializer
from rest_framework_simplejwt.exceptions import AuthenticationFailed, InvalidToken
from rest_framework_simplejwt.tokens import RefreshToken
from .models import User

class VersionedJWTAuthentication(JWTAuthentication):
    def get_user(self, token):
        user=super().get_user(token)
        if token.get('access_version',0)!=user.access_version:raise AuthenticationFailed('Access revoked. Sign in again.')
        return user

class VersionedTokenSerializer(TokenObtainPairSerializer):
    @classmethod
    def get_token(cls,user):
        token=super().get_token(user);token['access_version']=user.access_version;return token

class VersionedRefreshSerializer(TokenRefreshSerializer):
    def validate(self,attrs):
        token=RefreshToken(attrs['refresh'])
        user=User.objects.filter(pk=token.get('user_id'),is_active=True).first()
        if not user or token.get('access_version',0)!=user.access_version:raise InvalidToken('Access revoked. Sign in again.')
        return super().validate(attrs)
