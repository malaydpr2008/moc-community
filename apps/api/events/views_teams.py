"""Spec 017 Part A: team games, lasting teams, squads and team managers."""

from __future__ import annotations

from typing import Any

from django.db.models import Count, Q
from django.shortcuts import get_object_or_404
from drf_spectacular.utils import OpenApiParameter, extend_schema
from rest_framework import serializers, status
from rest_framework.parsers import FormParser, MultiPartParser
from rest_framework.permissions import AllowAny
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.throttling import ScopedRateThrottle
from rest_framework.views import APIView

from accounts.models import MemberProfile
from accounts.services.roles import member_is_global_admin
from core.history import record
from core.private_images import small_logo
from core.serializers import drawn_anew
from events.models import EventCategory, EventRegistration, LastingTeam, LastingTeamPlayer, TeamGame
from events.serializers_intake import IntakePromptOptionSerializer
from events.services import team_entries as te
from events.services import team_page
from events.services import teams as svc
from events.services.eligibility import effective_entries_close_at
from events.services.final_lists import is_locked_for
from events.services.intake import normalize_intake_prompts
from events.services.teams import TeamError

# --- serializers -------------------------------------------------------------------------------


class TeamRoleSerializer(serializers.Serializer):
    code = serializers.CharField(required=False, allow_blank=True)
    en = serializers.CharField(allow_blank=True)
    hi = serializers.CharField(allow_blank=True)
    one = serializers.BooleanField(required=False, help_text="Only one player may hold it.")


class TeamGameSerializer(serializers.Serializer):
    id = serializers.UUIDField()
    name = serializers.CharField()
    name_hi = serializers.CharField(allow_blank=True)
    roles = TeamRoleSerializer(many=True)
    playing = serializers.IntegerField()
    squad_max = serializers.IntegerField()
    active = serializers.BooleanField()
    teams = serializers.IntegerField(help_text="Teams of this game.")


class TeamGameInputSerializer(serializers.Serializer):
    name = serializers.CharField(required=False, allow_blank=True, max_length=120)
    name_hi = serializers.CharField(required=False, allow_blank=True, max_length=120)
    roles = TeamRoleSerializer(many=True, required=False)
    playing = serializers.IntegerField(required=False, min_value=1, max_value=50)
    squad_max = serializers.IntegerField(required=False, min_value=1, max_value=60)
    active = serializers.BooleanField(required=False)


class PersonSerializer(serializers.Serializer):
    id = serializers.UUIDField()
    full_name = serializers.CharField()
    avatar_url = serializers.CharField(allow_null=True)


class SquadPlayerSerializer(serializers.Serializer):
    id = serializers.UUIDField()
    member_id = serializers.UUIDField()
    full_name = serializers.CharField()
    avatar_url = serializers.CharField(allow_null=True)
    is_card = serializers.BooleanField(help_text="A card for someone not yet signed in.")
    roles = serializers.ListField(child=serializers.CharField())
    left_at = serializers.DateTimeField(allow_null=True)


class LastingTeamSerializer(serializers.Serializer):
    id = serializers.UUIDField()
    slug = serializers.CharField()
    name = serializers.CharField()
    name_hi = serializers.CharField(allow_blank=True)
    short_name = serializers.CharField(allow_blank=True)
    colour = serializers.CharField(allow_blank=True)
    area = serializers.CharField(allow_blank=True)
    active = serializers.BooleanField()
    logo_url = serializers.CharField(allow_null=True)
    game = TeamGameSerializer()
    manager = PersonSerializer(allow_null=True)
    players = SquadPlayerSerializer(many=True)
    former = SquadPlayerSerializer(many=True, help_text="Players who left (latest first).")
    can_manage = serializers.BooleanField()
    is_staff = serializers.BooleanField(
        help_text="Admin or Organizer: may choose the manager and hide."
    )
    version = serializers.IntegerField()


class LastingTeamSummarySerializer(serializers.Serializer):
    id = serializers.UUIDField()
    slug = serializers.CharField()
    name = serializers.CharField()
    name_hi = serializers.CharField(allow_blank=True)
    short_name = serializers.CharField(allow_blank=True)
    colour = serializers.CharField(allow_blank=True)
    active = serializers.BooleanField()
    logo_url = serializers.CharField(allow_null=True)
    game_id = serializers.UUIDField()
    game_name = serializers.CharField()
    game_name_hi = serializers.CharField(allow_blank=True)
    players = serializers.IntegerField()
    manager_name = serializers.CharField(allow_blank=True)
    can_manage = serializers.BooleanField()


class TeamListSerializer(serializers.Serializer):
    is_staff = serializers.BooleanField()
    teams = LastingTeamSummarySerializer(many=True)


class TeamInputSerializer(serializers.Serializer):
    game_id = serializers.UUIDField(required=False)
    name = serializers.CharField(required=False, allow_blank=True, max_length=120)
    name_hi = serializers.CharField(required=False, allow_blank=True, max_length=120)
    short_name = serializers.CharField(required=False, allow_blank=True, max_length=12)
    colour = serializers.CharField(required=False, allow_blank=True, max_length=9)
    area = serializers.CharField(required=False, allow_blank=True, max_length=120)
    active = serializers.BooleanField(required=False)


class TeamManagerInputSerializer(serializers.Serializer):
    member_id = serializers.UUIDField(allow_null=True)


class SquadAddSerializer(serializers.Serializer):
    member_id = serializers.UUIDField(required=False, allow_null=True)
    name = serializers.CharField(
        required=False, allow_blank=True, max_length=150, help_text="A new person: makes a card."
    )
    roles = serializers.ListField(child=serializers.CharField(), required=False)


class SquadRolesSerializer(serializers.Serializer):
    roles = serializers.ListField(child=serializers.CharField())


class TeamLogoSerializer(serializers.Serializer):
    logo = serializers.FileField()

    def validate_logo(self, value: Any) -> Any:
        return drawn_anew(value, small_logo)


class TeamProblemSerializer(serializers.Serializer):
    detail = serializers.CharField()
    code = serializers.CharField()
    value = serializers.CharField(allow_null=True, required=False)


# --- helpers -----------------------------------------------------------------------------------


def _profile(request: Request) -> MemberProfile | None:
    if not request.user or not request.user.is_authenticated:
        return None
    return getattr(request.user, "member_profile", None)


def _signed_in(request: Request) -> tuple[MemberProfile | None, Response | None]:
    member = _profile(request)
    if member is None:
        return None, _problem(TeamError("signed_out"))
    return member, None


def _problem(exc: TeamError) -> Response:
    code = exc.code
    http = {
        "forbidden": status.HTTP_403_FORBIDDEN,
        "override_cap_forbidden": status.HTTP_403_FORBIDDEN,
        "signed_out": status.HTTP_403_FORBIDDEN,
        "already_in": status.HTTP_409_CONFLICT,
        "team_entered": status.HTTP_409_CONFLICT,
        "lists_locked": status.HTTP_409_CONFLICT,
        "entry_limit_exceeded": status.HTTP_409_CONFLICT,
    }.get(code, status.HTTP_400_BAD_REQUEST)
    value = exc.params.get("value")
    return Response(
        {"detail": code, "code": code, "value": None if value is None else str(value)}, status=http
    )


def _url(field: Any) -> str | None:
    return field.url if field else None


def _game(game: TeamGame, teams: int | None = None) -> dict[str, Any]:
    return {
        "id": game.pk,
        "name": game.name,
        "name_hi": game.name_hi,
        "roles": game.roles or [],
        "playing": game.playing,
        "squad_max": game.squad_max,
        "active": game.active,
        "teams": svc.game_in_use(game) if teams is None else teams,
    }


def _player(p: LastingTeamPlayer) -> dict[str, Any]:
    return {
        "id": p.pk,
        "member_id": p.member_id,
        "full_name": p.member.full_name,
        "avatar_url": _url(p.member.avatar),
        "is_card": p.member.user_id is None,
        "roles": p.roles or [],
        "left_at": p.left_at,
    }


def _team(team: LastingTeam, member: MemberProfile | None) -> dict[str, Any]:
    manager = svc.manager_of(team)
    return {
        "id": team.pk,
        "slug": team.slug,
        "name": team.name,
        "name_hi": team.name_hi,
        "short_name": team.short_name,
        "colour": team.colour,
        "area": team.area,
        "active": team.active,
        "logo_url": _url(team.logo),
        "game": _game(team.game),
        "manager": (
            {"id": manager.pk, "full_name": manager.full_name, "avatar_url": _url(manager.avatar)}
            if manager
            else None
        ),
        "players": [_player(p) for p in svc.squad(team)],
        "former": [_player(p) for p in svc.former(team)],
        "can_manage": svc.can_manage_team(member, team),
        "is_staff": svc.is_team_staff(member),
        "version": team.version,
    }


def _team_for(request: Request, team_id: str) -> tuple[Any, Any, Response | None]:
    member, denied = _signed_in(request)
    if denied:
        return None, None, denied
    team = get_object_or_404(LastingTeam.objects.select_related("game"), pk=team_id)
    if not svc.can_manage_team(member, team):
        return None, None, _problem(TeamError("forbidden"))
    return member, team, None


# --- team games --------------------------------------------------------------------------------


class TeamGameListView(APIView):
    permission_classes = [AllowAny]

    @extend_schema(
        operation_id="listTeamGames",
        summary="Games played by teams, with their team roles (hidden ones for Admins)",
        tags=["Teams"],
        responses={200: TeamGameSerializer(many=True)},
    )
    def get(self, request: Request) -> Response:
        member = _profile(request)
        qs = TeamGame.objects.annotate(n=Count("teams"))
        if member is None or not member_is_global_admin(member):
            qs = qs.filter(active=True)
        return Response([_game(g, g.n) for g in qs])

    @extend_schema(
        operation_id="createTeamGame",
        summary="Add a team game (Admin)",
        tags=["Teams"],
        request=TeamGameInputSerializer,
        responses={201: TeamGameSerializer, 400: TeamProblemSerializer, 403: TeamProblemSerializer},
    )
    def post(self, request: Request) -> Response:
        member = _profile(request)
        if member is None or not member_is_global_admin(member):
            return _problem(TeamError("forbidden"))
        s = TeamGameInputSerializer(data=request.data)
        s.is_valid(raise_exception=True)
        data = dict(s.validated_data)
        if not (data.get("name") or data.get("name_hi") or "").strip():
            return _problem(TeamError("name_needed"))
        try:
            data["roles"] = svc.clean_roles(data.get("roles", []))
        except TeamError as exc:
            return _problem(exc)
        data["name"] = (data.get("name") or data.get("name_hi") or "").strip()
        game = TeamGame.objects.create(**data)
        record(member, "team_game.create", "team_game", game.pk, game.name)
        return Response(_game(game), status=status.HTTP_201_CREATED)


class TeamGameDetailView(APIView):
    permission_classes = [AllowAny]

    def _admin(self, request: Request) -> tuple[Any, Response | None]:
        member = _profile(request)
        if member is None or not member_is_global_admin(member):
            return None, _problem(TeamError("forbidden"))
        return member, None

    @extend_schema(
        operation_id="updateTeamGame",
        summary="Change a team game: names, team roles, how many play (Admin)",
        tags=["Teams"],
        request=TeamGameInputSerializer,
        responses={200: TeamGameSerializer, 400: TeamProblemSerializer, 403: TeamProblemSerializer},
    )
    def patch(self, request: Request, game_id: str) -> Response:
        member, denied = self._admin(request)
        if denied:
            return denied
        game = get_object_or_404(TeamGame, pk=game_id)
        s = TeamGameInputSerializer(data=request.data, partial=True)
        s.is_valid(raise_exception=True)
        data = dict(s.validated_data)
        if "roles" in data:
            try:
                data["roles"] = svc.clean_roles(data["roles"])
            except TeamError as exc:
                return _problem(exc)
        if "name" in data:
            data["name"] = data["name"].strip()
            if not (data["name"] or game.name_hi):
                return _problem(TeamError("name_needed"))
        for key, value in data.items():
            setattr(game, key, value)
        game.save()
        record(member, "team_game.edit", "team_game", game.pk, game.name, {"fields": sorted(data)})
        return Response(_game(game))

    @extend_schema(
        operation_id="deleteTeamGame",
        summary="Delete a team game; hidden instead while teams use it (Admin)",
        tags=["Teams"],
        responses={200: TeamGameSerializer, 204: None, 403: TeamProblemSerializer},
    )
    def delete(self, request: Request, game_id: str) -> Response:
        member, denied = self._admin(request)
        if denied:
            return denied
        game = get_object_or_404(TeamGame, pk=game_id)
        if svc.game_in_use(game):
            game.active = False
            game.save(update_fields=["active", "updated_at"])
            record(member, "team_game.hide", "team_game", game.pk, game.name)
            return Response(_game(game))
        record(member, "team_game.delete", "team_game", game.pk, game.name)
        game.delete()
        return Response(status=status.HTTP_204_NO_CONTENT)


# --- teams -------------------------------------------------------------------------------------


class TeamListView(APIView):
    permission_classes = [AllowAny]

    @extend_schema(
        operation_id="listTeams",
        summary="Teams I can run: all for Admins and Organizers, else the ones I manage",
        tags=["Teams"],
        responses={200: TeamListSerializer, 403: TeamProblemSerializer},
    )
    def get(self, request: Request) -> Response:
        member, denied = _signed_in(request)
        if denied:
            return denied
        staff = svc.is_team_staff(member)
        qs = LastingTeam.objects.select_related("game").annotate(
            n=Count("players", filter=Q(players__left_at__isnull=True))
        )
        mine = svc.managed_team_ids(member)
        if not staff or request.query_params.get("mine"):
            qs = qs.filter(pk__in=mine)
        teams = []
        for t in qs:
            manager = svc.manager_of(t)
            teams.append(
                {
                    "id": t.pk,
                    "slug": t.slug,
                    "name": t.name,
                    "name_hi": t.name_hi,
                    "short_name": t.short_name,
                    "colour": t.colour,
                    "active": t.active,
                    "logo_url": _url(t.logo),
                    "game_id": t.game_id,
                    "game_name": t.game.name,
                    "game_name_hi": t.game.name_hi,
                    "players": t.n,
                    "manager_name": manager.full_name if manager else "",
                    "can_manage": staff or t.pk in mine,
                }
            )
        return Response({"is_staff": staff, "teams": teams})

    @extend_schema(
        operation_id="createTeam",
        summary="Start a team (a member who starts one becomes its manager)",
        tags=["Teams"],
        request=TeamInputSerializer,
        responses={
            201: LastingTeamSerializer,
            400: TeamProblemSerializer,
            403: TeamProblemSerializer,
        },
    )
    def post(self, request: Request) -> Response:
        member, denied = _signed_in(request)
        if denied:
            return denied
        s = TeamInputSerializer(data=request.data)
        s.is_valid(raise_exception=True)
        data = dict(s.validated_data)
        game_id = data.pop("game_id", None)
        if game_id is None:
            return _problem(TeamError("game_needed"))
        game = get_object_or_404(TeamGame, pk=game_id)
        try:
            team = svc.create_team(member, game, data)
        except TeamError as exc:
            return _problem(exc)
        return Response(_team(team, member), status=status.HTTP_201_CREATED)


class TeamDetailView(APIView):
    permission_classes = [AllowAny]

    @extend_schema(
        operation_id="getTeam",
        summary="A team with its squad (its manager, Admins and Organizers)",
        tags=["Teams"],
        responses={200: LastingTeamSerializer, 403: TeamProblemSerializer},
    )
    def get(self, request: Request, team_id: str) -> Response:
        member, team, denied = _team_for(request, team_id)
        if denied:
            return denied
        return Response(_team(team, member))

    @extend_schema(
        operation_id="updateTeam",
        summary="Change a team's name, short name, colour, area (or hide it: Admins, Organizers)",
        tags=["Teams"],
        request=TeamInputSerializer,
        responses={
            200: LastingTeamSerializer,
            400: TeamProblemSerializer,
            403: TeamProblemSerializer,
        },
    )
    def patch(self, request: Request, team_id: str) -> Response:
        member, team, denied = _team_for(request, team_id)
        if denied:
            return denied
        s = TeamInputSerializer(data=request.data, partial=True)
        s.is_valid(raise_exception=True)
        data = dict(s.validated_data)
        data.pop("game_id", None)
        try:
            svc.update_team(member, team, data)
        except TeamError as exc:
            return _problem(exc)
        return Response(_team(team, member))

    @extend_schema(
        operation_id="deleteTeam",
        summary="Delete a team that is in no event (Admins, Organizers)",
        tags=["Teams"],
        responses={204: None, 403: TeamProblemSerializer, 409: TeamProblemSerializer},
    )
    def delete(self, request: Request, team_id: str) -> Response:
        member, team, denied = _team_for(request, team_id)
        if denied:
            return denied
        try:
            svc.delete_team(member, team)
        except TeamError as exc:
            return _problem(exc)
        return Response(status=status.HTTP_204_NO_CONTENT)


class TeamLogoView(APIView):
    permission_classes = [AllowAny]
    parser_classes = [MultiPartParser, FormParser]
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "picture"

    @extend_schema(
        operation_id="uploadTeamLogo",
        summary="Upload a team's logo (JPEG/PNG/WebP, max 5 MB)",
        tags=["Teams"],
        request=TeamLogoSerializer,
        responses={200: LastingTeamSerializer, 403: TeamProblemSerializer},
    )
    def post(self, request: Request, team_id: str) -> Response:
        member, team, denied = _team_for(request, team_id)
        if denied:
            return denied
        s = TeamLogoSerializer(data=request.data)
        s.is_valid(raise_exception=True)
        svc.set_logo(member, team, s.validated_data["logo"])
        return Response(_team(team, member))


class TeamManagerView(APIView):
    permission_classes = [AllowAny]

    @extend_schema(
        operation_id="setTeamManager",
        summary="Choose or clear a team's manager (Admins and Organizers)",
        tags=["Teams"],
        request=TeamManagerInputSerializer,
        responses={200: LastingTeamSerializer, 403: TeamProblemSerializer},
    )
    def put(self, request: Request, team_id: str) -> Response:
        member, team, denied = _team_for(request, team_id)
        if denied:
            return denied
        s = TeamManagerInputSerializer(data=request.data)
        s.is_valid(raise_exception=True)
        chosen = None
        if s.validated_data["member_id"]:
            chosen = get_object_or_404(MemberProfile, pk=s.validated_data["member_id"])
        try:
            svc.set_manager(member, team, chosen)
        except TeamError as exc:
            return _problem(exc)
        return Response(_team(team, member))


class TeamPersonSerializer(serializers.Serializer):
    id = serializers.UUIDField()
    full_name = serializers.CharField()
    avatar_url = serializers.CharField(allow_null=True)
    is_card = serializers.BooleanField()
    in_squad = serializers.BooleanField()


class TeamPeopleView(APIView):
    """Names to add to a squad: names and photos only, and only of people whom they may find."""

    permission_classes = [AllowAny]
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "team_people"

    @extend_schema(
        operation_id="searchTeamPeople",
        summary="Find people to add to a squad (names and photos only)",
        tags=["Teams"],
        parameters=[OpenApiParameter(name="q", type=str, required=True)],
        responses={200: TeamPersonSerializer(many=True), 403: TeamProblemSerializer},
    )
    def get(self, request: Request, team_id: str) -> Response:
        member, team, denied = _team_for(request, team_id)
        if denied:
            return denied
        q = (request.query_params.get("q") or "").strip()
        if len(q) < 2:
            return Response([])
        in_squad = {p.member_id for p in svc.squad(team)}
        qs = (
            svc.people_for(member, team)
            .filter(Q(full_name__icontains=q) | Q(full_name_hi__icontains=q))
            .order_by("full_name")[:20]
        )
        return Response(
            [
                {
                    "id": m.pk,
                    "full_name": m.full_name,
                    "avatar_url": _url(m.avatar),
                    "is_card": m.user_id is None,
                    "in_squad": m.pk in in_squad,
                }
                for m in qs
            ]
        )


class TeamPlayersView(APIView):
    permission_classes = [AllowAny]

    @extend_schema(
        operation_id="addTeamPlayer",
        summary="Add a player to the squad: a member, or a new person by name (makes a card)",
        tags=["Teams"],
        request=SquadAddSerializer,
        responses={
            200: LastingTeamSerializer,
            400: TeamProblemSerializer,
            409: TeamProblemSerializer,
        },
    )
    def post(self, request: Request, team_id: str) -> Response:
        member, team, denied = _team_for(request, team_id)
        if denied:
            return denied
        s = SquadAddSerializer(data=request.data)
        s.is_valid(raise_exception=True)
        person = None
        if s.validated_data.get("member_id"):
            person = get_object_or_404(
                svc.people_for(member, team), pk=s.validated_data["member_id"]
            )
        try:
            svc.add_player(
                member,
                team,
                member=person,
                name=s.validated_data.get("name") or "",
                roles=s.validated_data.get("roles") or [],
            )
        except TeamError as exc:
            return _problem(exc)
        return Response(_team(team, member))


class TeamPlayerDetailView(APIView):
    permission_classes = [AllowAny]

    def _player(self, request: Request, team_id: str, player_id: str) -> tuple[Any, Any, Any]:
        member, team, denied = _team_for(request, team_id)
        if denied:
            return None, None, denied
        player = get_object_or_404(
            LastingTeamPlayer.objects.select_related("member", "team__game"),
            pk=player_id,
            team=team,
        )
        return member, player, None

    @extend_schema(
        operation_id="setTeamPlayerRoles",
        summary="Set a player's team roles (captain, vice-captain, ...)",
        tags=["Teams"],
        request=SquadRolesSerializer,
        responses={200: LastingTeamSerializer, 400: TeamProblemSerializer},
    )
    def patch(self, request: Request, team_id: str, player_id: str) -> Response:
        member, player, denied = self._player(request, team_id, player_id)
        if denied:
            return denied
        s = SquadRolesSerializer(data=request.data)
        s.is_valid(raise_exception=True)
        try:
            svc.set_roles(member, player, s.validated_data["roles"])
        except TeamError as exc:
            return _problem(exc)
        return Response(_team(player.team, member))

    @extend_schema(
        operation_id="removeTeamPlayer",
        summary="Take a player out of the squad (past events keep them)",
        tags=["Teams"],
        responses={200: LastingTeamSerializer, 403: TeamProblemSerializer},
    )
    def delete(self, request: Request, team_id: str, player_id: str) -> Response:
        member, player, denied = self._player(request, team_id, player_id)
        if denied:
            return denied
        svc.remove_player(member, player)
        return Response(_team(player.team, member))


class TeamPlayerBackView(APIView):
    permission_classes = [AllowAny]

    @extend_schema(
        operation_id="bringBackTeamPlayer",
        summary="Undo taking a player out",
        tags=["Teams"],
        request=None,
        responses={200: LastingTeamSerializer, 409: TeamProblemSerializer},
    )
    def post(self, request: Request, team_id: str, player_id: str) -> Response:
        member, team, denied = _team_for(request, team_id)
        if denied:
            return denied
        player = get_object_or_404(
            LastingTeamPlayer.objects.select_related("member"), pk=player_id, team=team
        )
        try:
            svc.bring_back(member, player)
        except TeamError as exc:
            return _problem(exc)
        return Response(_team(team, member))


# --- Part B: entering a team into an event group --------------------------------------------


class EntryPlayerSerializer(serializers.Serializer):
    member_id = serializers.UUIDField()
    full_name = serializers.CharField()
    avatar_url = serializers.CharField(allow_null=True)
    roles = serializers.ListField(child=serializers.CharField())
    in_entry = serializers.BooleanField(help_text="In this team's entry for the group.")
    in_squad = serializers.BooleanField(help_text="In the team's squad now.")
    misfit = serializers.ListField(
        child=serializers.CharField(), help_text="'age' / 'gender' when the player doesn't match."
    )
    other_team = serializers.CharField(
        allow_null=True, help_text="Already in this team entry of the same activity."
    )


class EntryLimitsSerializer(serializers.Serializer):
    squad_min = serializers.IntegerField(allow_null=True)
    squad_max = serializers.IntegerField(allow_null=True)
    playing = serializers.IntegerField(allow_null=True)


class EntryMatchSerializer(serializers.Serializer):
    id = serializers.UUIDField()
    round_label = serializers.CharField(allow_blank=True)
    round_label_hi = serializers.CharField(allow_blank=True)
    opponent = serializers.CharField()
    status = serializers.CharField()
    scheduled_at = serializers.DateTimeField(allow_null=True)


class EntryTeamSerializer(serializers.Serializer):
    id = serializers.UUIDField()
    name = serializers.CharField()
    name_hi = serializers.CharField(allow_blank=True)
    colour = serializers.CharField(allow_blank=True)
    logo_url = serializers.CharField(allow_null=True)
    game_name = serializers.CharField()
    game_name_hi = serializers.CharField(allow_blank=True)
    roles = TeamRoleSerializer(many=True)
    limits = EntryLimitsSerializer()
    registration_id = serializers.UUIDField(allow_null=True)
    players = EntryPlayerSerializer(many=True)
    matches = EntryMatchSerializer(many=True, help_text="The entry's matches (pick each XI).")


class TeamEntryStateSerializer(serializers.Serializer):
    group_id = serializers.UUIDField()
    entries_open = serializers.BooleanField()
    closes_at = serializers.DateTimeField(
        allow_null=True, help_text="The activity's own closing time, else the event's."
    )
    runs_event = serializers.BooleanField(
        help_text="An Organizer of this event: may enter any team."
    )
    limits = EntryLimitsSerializer()
    age_group_filter = serializers.CharField(allow_blank=True)
    gender_filter = serializers.CharField(allow_blank=True)
    intake_prompts = IntakePromptOptionSerializer(many=True)
    rules_declaration_required = serializers.BooleanField()
    rules_declaration_text = serializers.CharField(allow_blank=True)
    rules_declaration_text_hi = serializers.CharField(allow_blank=True)
    teams = EntryTeamSerializer(many=True)
    needs_playing = serializers.BooleanField(
        help_text="The first team here must say how many of a team play in a match."
    )
    unlinked_entries = serializers.IntegerField(
        help_text="Team entries in this group with no team page yet (imported or added by hand)."
    )
    suggested_game_id = serializers.UUIDField(
        allow_null=True, help_text="The one active team game named like this activity."
    )


class TeamsByNameInputSerializer(serializers.Serializer):
    names = serializers.ListField(
        child=serializers.CharField(max_length=120), min_length=1, max_length=64
    )
    playing = serializers.IntegerField(required=False, allow_null=True, min_value=1, max_value=60)


class TeamsByNameResultSerializer(serializers.Serializer):
    added = serializers.IntegerField()
    skipped = serializers.ListField(
        child=serializers.CharField(), help_text="Names that were in the group already."
    )
    state = TeamEntryStateSerializer()


class LinkTeamsInputSerializer(serializers.Serializer):
    game_id = serializers.UUIDField()


class EntryPlayerAddInputSerializer(serializers.Serializer):
    member_id = serializers.UUIDField(required=False, allow_null=True)
    name = serializers.CharField(required=False, allow_blank=True, max_length=150)
    names = serializers.ListField(
        child=serializers.CharField(max_length=150, allow_blank=True),
        required=False,
        max_length=60,
        help_text="Spec 065: many new players at once; names already in the team are left out.",
    )
    override_cap = serializers.BooleanField(required=False, default=False)


class TeamEntryInputSerializer(serializers.Serializer):
    team_id = serializers.UUIDField()
    member_ids = serializers.ListField(child=serializers.UUIDField(), required=False)
    override_cap = serializers.BooleanField(required=False, default=False)
    custom_responses = serializers.DictField(
        child=serializers.CharField(allow_blank=True, allow_null=True),
        required=False,
        help_text="Answers to the activity's own questions, by question key.",
    )
    rules_declaration_accepted = serializers.BooleanField(required=False, default=False)


class EntrySquadRowSerializer(serializers.Serializer):
    member_id = serializers.UUIDField()
    roles = serializers.ListField(child=serializers.CharField(), required=False)


class EntrySquadInputSerializer(serializers.Serializer):
    players = EntrySquadRowSerializer(many=True)
    override_cap = serializers.BooleanField(required=False, default=False)


def _entry_team(category: EventCategory, team: LastingTeam) -> dict[str, Any]:
    entry = te.entry_of(category, team)
    rows: dict[Any, dict[str, Any]] = {}
    for p in svc.squad(team):
        rows[p.member_id] = {"member": p.member, "roles": list(p.roles or []), "in_squad": True}
    if entry:
        for m in entry.team.members.select_related("member"):
            if m.member_id is None:
                continue
            row = rows.setdefault(m.member_id, {"member": m.member, "in_squad": False})
            row["roles"] = list(m.roles or [])
            row["in_entry"] = True
    clash = te.clashes(category, list(rows), entry.team if entry else None)
    players = [
        {
            "member_id": mid,
            "full_name": r["member"].full_name,
            "avatar_url": _url(r["member"].avatar),
            "roles": r.get("roles", []),
            "in_entry": bool(r.get("in_entry")),
            "in_squad": r["in_squad"],
            "misfit": te.fits(r["member"], category),
            "other_team": clash.get(mid),
        }
        for mid, r in rows.items()
    ]
    players.sort(key=lambda p: p["full_name"].lower())
    # The name may have been put right in this event only.
    renamed = entry is not None and entry.team.name != team.name
    return {
        "id": team.pk,
        "name": entry.team.name if renamed else team.name,
        "name_hi": entry.team.name_hi if renamed else team.name_hi,
        "colour": team.colour,
        "logo_url": _url(team.logo),
        "game_name": team.game.name,
        "game_name_hi": team.game.name_hi,
        "roles": team.game.roles or [],
        "limits": te.limits(category, team),
        "registration_id": entry.pk if entry else None,
        "players": players,
        "matches": _entry_matches(entry) if entry else [],
    }


def _entry_matches(entry: EventRegistration) -> list[dict[str, Any]]:
    from django.db.models import Q

    from events.models import Match

    rows = (
        Match.objects.filter(Q(side_a_registration=entry) | Q(side_b_registration=entry))
        .exclude(status=Match.Status.CANCELLED)
        .select_related("side_a_registration__team", "side_b_registration__team")
        .order_by("round_number", "scheduled_at")
    )
    out = []
    for m in rows:
        other = m.side_b_name if m.side_a_registration_id == entry.pk else m.side_a_name
        out.append(
            {
                "id": m.pk,
                "round_label": m.round_label,
                "round_label_hi": m.round_label_hi,
                "opponent": other,
                "status": m.status,
                "scheduled_at": m.scheduled_at,
            }
        )
    return out


class CategoryTeamEntryView(APIView):
    permission_classes = [AllowAny]

    def _group(self, request: Request, category_id: str) -> tuple[Any, Any, Response | None]:
        member, denied = _signed_in(request)
        if denied:
            return None, None, denied
        category = get_object_or_404(
            EventCategory.objects.select_related("module__festival"), pk=category_id
        )
        return member, category, None

    @extend_schema(
        operation_id="getTeamEntries",
        summary="Teams I can enter into this group, their squads and checks",
        tags=["Teams"],
        responses={200: TeamEntryStateSerializer, 403: TeamProblemSerializer},
    )
    def get(self, request: Request, category_id: str) -> Response:
        member, category, denied = self._group(request, category_id)
        if denied:
            return denied
        festival = category.module.festival
        runs = te.runs_event(member, category) and not is_locked_for(member, festival)
        qs = LastingTeam.objects.select_related("game").filter(active=True)
        if not runs:
            qs = qs.filter(pk__in=svc.managed_team_ids(member))
        entered = EventRegistration.objects.filter(
            category=category, status__in=te.ACTIVE, team__lasting_team__isnull=False
        ).values("team__lasting_team")
        qs = qs.exclude(Q(game__in=te.of_other_games(category)) & ~Q(pk__in=entered))
        module_names = {
            n.strip().lower() for n in (category.module.name, category.module.name_hi) if n
        }
        teams = sorted(
            qs,
            key=lambda t: (
                not ({t.game.name.lower(), t.game.name_hi.lower()} & module_names),
                t.name.lower(),
            ),
        )
        module = category.module
        return Response(
            {
                "group_id": category.pk,
                "entries_open": te.entries_open(category),
                "closes_at": effective_entries_close_at(module),
                "runs_event": runs,
                "limits": te.limits(category),
                "age_group_filter": category.age_group_filter,
                "gender_filter": category.gender_filter,
                "intake_prompts": normalize_intake_prompts(module.intake_prompts),
                "rules_declaration_required": module.rules_declaration_required,
                "rules_declaration_text": module.rules_declaration_text,
                "rules_declaration_text_hi": module.rules_declaration_text_hi,
                "teams": [_entry_team(category, t) for t in teams],
                "needs_playing": runs and te.needs_playing(category),
                "unlinked_entries": te.unlinked_entries(category) if runs else 0,
                "suggested_game_id": getattr(te.suggested_game(category), "pk", None)
                if runs
                else None,
            }
        )

    @extend_schema(
        operation_id="enterTeam",
        summary="Enter a team into this group: its squad (or the chosen players) is copied",
        tags=["Teams"],
        request=TeamEntryInputSerializer,
        responses={
            201: EntryTeamSerializer,
            400: TeamProblemSerializer,
            403: TeamProblemSerializer,
            409: TeamProblemSerializer,
        },
    )
    def post(self, request: Request, category_id: str) -> Response:
        member, category, denied = self._group(request, category_id)
        if denied:
            return denied
        s = TeamEntryInputSerializer(data=request.data)
        s.is_valid(raise_exception=True)
        override_cap = bool(s.validated_data.get("override_cap", False))
        if override_cap and not te.runs_event(member, category):
            return _problem(TeamError("override_cap_forbidden"))
        team = get_object_or_404(
            LastingTeam.objects.select_related("game"), pk=s.validated_data["team_id"]
        )
        try:
            te.enter_team(
                member,
                category,
                team,
                s.validated_data.get("member_ids"),
                override_cap=override_cap,
                extras=s.validated_data,
            )
        except TeamError as exc:
            return _problem(exc)
        return Response(_entry_team(category, team), status=status.HTTP_201_CREATED)


class RegistrationSquadView(APIView):
    permission_classes = [AllowAny]

    @extend_schema(
        operation_id="setEntrySquad",
        summary="Change who is in a team's entry, and their roles (the team's squad stays)",
        tags=["Teams"],
        request=EntrySquadInputSerializer,
        responses={
            200: EntryTeamSerializer,
            400: TeamProblemSerializer,
            403: TeamProblemSerializer,
            409: TeamProblemSerializer,
        },
    )
    def put(self, request: Request, registration_id: str) -> Response:
        member, denied = _signed_in(request)
        if denied:
            return denied
        registration = get_object_or_404(
            EventRegistration.objects.select_related(
                "category__module__festival", "team__lasting_team__game"
            ),
            pk=registration_id,
        )
        s = EntrySquadInputSerializer(data=request.data)
        s.is_valid(raise_exception=True)
        override_cap = bool(s.validated_data.get("override_cap", False))
        if override_cap and not te.runs_event(member, registration.category):
            return _problem(TeamError("override_cap_forbidden"))
        try:
            te.change_entry_squad(
                member,
                registration,
                s.validated_data["players"],
                override_cap=override_cap,
            )
        except TeamError as exc:
            return _problem(exc)
        lasting = registration.team.lasting_team
        return Response(_entry_team(registration.category, lasting))


class CategoryTeamLinkView(APIView):
    """Spec 031: give the group's imported team entries team pages, so players can be added."""

    permission_classes = [AllowAny]

    @extend_schema(
        operation_id="linkImportedTeams",
        summary="Make team pages for this group's team entries that have none (Organizers)",
        tags=["Teams"],
        request=LinkTeamsInputSerializer,
        responses={
            200: TeamEntryStateSerializer,
            400: TeamProblemSerializer,
            403: TeamProblemSerializer,
        },
    )
    def post(self, request: Request, category_id: str) -> Response:
        member, denied = _signed_in(request)
        if denied:
            return denied
        category = get_object_or_404(
            EventCategory.objects.select_related("module__festival"), pk=category_id
        )
        s = LinkTeamsInputSerializer(data=request.data)
        s.is_valid(raise_exception=True)
        game = get_object_or_404(TeamGame, pk=s.validated_data["game_id"])
        try:
            te.link_imported_teams(member, category, game)
        except TeamError as exc:
            return _problem(exc)
        return CategoryTeamEntryView().get(request, category_id)


class CategoryTeamsByNameView(APIView):
    """Spec 065: enter teams that have only a name so far; their players come later."""

    permission_classes = [AllowAny]

    @extend_schema(
        operation_id="addTeamsByName",
        summary="Enter teams by name only, one or many (who runs the event)",
        tags=["Teams"],
        request=TeamsByNameInputSerializer,
        responses={
            200: TeamsByNameResultSerializer,
            400: TeamProblemSerializer,
            403: TeamProblemSerializer,
            409: TeamProblemSerializer,
        },
    )
    def post(self, request: Request, category_id: str) -> Response:
        member, denied = _signed_in(request)
        if denied:
            return denied
        category = get_object_or_404(
            EventCategory.objects.select_related("module__festival"), pk=category_id
        )
        s = TeamsByNameInputSerializer(data=request.data)
        s.is_valid(raise_exception=True)
        try:
            added, skipped = te.add_teams_by_name(
                member, category, s.validated_data["names"], s.validated_data.get("playing")
            )
        except TeamError as exc:
            return _problem(exc)
        state = CategoryTeamEntryView().get(request, category_id).data
        return Response({"added": added, "skipped": skipped, "state": state})


class RegistrationSquadAddView(APIView):
    """Spec 031: add one player to a team entry (and its squad); a new name gets a card."""

    permission_classes = [AllowAny]

    @extend_schema(
        operation_id="addEntryPlayer",
        summary="Add a player to a team entry by name or member card",
        tags=["Teams"],
        request=EntryPlayerAddInputSerializer,
        responses={
            200: EntryTeamSerializer,
            400: TeamProblemSerializer,
            403: TeamProblemSerializer,
            409: TeamProblemSerializer,
        },
    )
    def post(self, request: Request, registration_id: str) -> Response:
        member, denied = _signed_in(request)
        if denied:
            return denied
        registration = get_object_or_404(
            EventRegistration.objects.select_related(
                "category__module__festival", "team__lasting_team__game"
            ),
            pk=registration_id,
        )
        s = EntryPlayerAddInputSerializer(data=request.data)
        s.is_valid(raise_exception=True)
        override_cap = bool(s.validated_data.get("override_cap", False))
        if override_cap and not te.runs_event(member, registration.category):
            return _problem(TeamError("override_cap_forbidden"))
        who = None
        if s.validated_data.get("member_id"):
            team = registration.team.lasting_team if registration.team else None
            who = get_object_or_404(svc.people_for(member, team), pk=s.validated_data["member_id"])
        names = s.validated_data.get("names")
        try:
            if names:
                te.add_entry_players(member, registration, names)
            else:
                te.add_entry_player(
                    member,
                    registration,
                    member=who,
                    name=s.validated_data.get("name") or "",
                    override_cap=override_cap,
                )
        except TeamError as exc:
            return _problem(exc)
        return Response(_entry_team(registration.category, registration.team.lasting_team))


# --- Part D: the public team page -------------------------------------------------------------


class PublicTeamPlayerSerializer(serializers.Serializer):
    full_name = serializers.CharField()
    avatar_url = serializers.CharField(allow_null=True)
    roles = serializers.ListField(child=serializers.CharField())


class PublicTeamEventSerializer(serializers.Serializer):
    festival_slug = serializers.CharField()
    festival_title = serializers.CharField(allow_blank=True)
    festival_title_hi = serializers.CharField(allow_blank=True)
    start_date = serializers.DateField(allow_null=True)
    module_name = serializers.CharField(allow_blank=True)
    module_name_hi = serializers.CharField(allow_blank=True)
    module_slug = serializers.CharField()
    category_id = serializers.UUIDField()
    category_name = serializers.CharField(allow_blank=True)
    category_name_hi = serializers.CharField(allow_blank=True)
    place = serializers.IntegerField(allow_null=True)
    played = serializers.IntegerField()
    won = serializers.IntegerField()
    lost = serializers.IntegerField()
    drawn = serializers.IntegerField()
    players = serializers.ListField(
        child=serializers.CharField(), help_text="The squad for that event."
    )


class TeamMedalsSerializer(serializers.Serializer):
    gold = serializers.IntegerField()
    silver = serializers.IntegerField()
    bronze = serializers.IntegerField()


class PublicTeamSerializer(serializers.Serializer):
    slug = serializers.CharField()
    name = serializers.CharField()
    name_hi = serializers.CharField(allow_blank=True)
    short_name = serializers.CharField(allow_blank=True)
    colour = serializers.CharField(allow_blank=True)
    area = serializers.CharField(allow_blank=True)
    logo_url = serializers.CharField(allow_null=True)
    game_name = serializers.CharField()
    game_name_hi = serializers.CharField(allow_blank=True)
    roles = TeamRoleSerializer(many=True)
    manager_name = serializers.CharField(allow_blank=True)
    players = PublicTeamPlayerSerializer(many=True)
    events = PublicTeamEventSerializer(many=True)
    medals = TeamMedalsSerializer()


class PublicTeamView(APIView):
    permission_classes = [AllowAny]

    @extend_schema(
        operation_id="getPublicTeam",
        summary="A team's public page: squad (names, photos, roles), events, results, medals",
        tags=["Teams"],
        responses={200: PublicTeamSerializer},
    )
    def get(self, request: Request, slug: str) -> Response:
        team = get_object_or_404(LastingTeam.objects.select_related("game"), slug=slug, active=True)
        return Response(team_page.public_team(team))
