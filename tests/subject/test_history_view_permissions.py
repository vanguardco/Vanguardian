from types import SimpleNamespace
from unittest.mock import Mock, patch

from django.core.exceptions import PermissionDenied
from django.test import RequestFactory, SimpleTestCase
from django.views import View

from apps.identity.application.permissions import ALL_PERMISSION_DEFINITIONS
from apps.identity.public import AuthorizationContext
from apps.subject.presentation.web.views import SubjectDetailView
from apps.subject.presentation.web.views.field_audit_history import SubjectFieldAuditHistoryView


class HistoryViewPermissionTests(SimpleTestCase):
    def setUp(self):
        self.request = RequestFactory().get("/api/field-history/?field_template_id=50&form=628")
        self.request.user = SimpleNamespace(id=7, pk=7, is_authenticated=True, is_active=True, is_superuser=False)
        self.request.authorization_context = AuthorizationContext(study_id=1, study_site_id=2, source="test", raw={})

    def test_history_permissions_are_registered_separately_from_certification(self):
        codes = {definition.permission_code for definition in ALL_PERMISSION_DEFINITIONS}

        self.assertIn("EVENT_ATTESTATION.VIEW", codes)
        self.assertIn("FIELD_AUDIT_HISTORY.VIEW", codes)
        self.assertIn("EVENT_CERTIFICATION.CERTIFY", codes)
        self.assertIn("EVENT_ATTESTATION.REVOKE", codes)

    def test_subject_view_alone_cannot_access_field_audit_history_api(self):
        with patch(
            "apps.identity.presentation.access.ContextualAuthorizationService.can",
            side_effect=lambda **kwargs: SimpleNamespace(
                allowed=kwargs["permission"] == "SUBJECT.VIEW",
                reason="Field history permission is required.",
            ),
        ) as authorization:
            with self.assertRaises(PermissionDenied):
                SubjectFieldAuditHistoryView.as_view()(
                    self.request, study_id=1, subject_id=20, visit_id=30, crf_template_id=40,
                )

        self.assertEqual(authorization.call_args.kwargs["permission"], "FIELD_AUDIT_HISTORY.VIEW")

    def test_field_history_permission_allows_reading_without_certification_permission(self):
        service = Mock()
        service.get_field_audit_history.return_value = {"rows": [], "total_count": 0}
        with (
            patch(
                "apps.identity.presentation.access.ContextualAuthorizationService.can",
                side_effect=lambda **kwargs: SimpleNamespace(
                    allowed=kwargs["permission"] == "FIELD_AUDIT_HISTORY.VIEW",
                    reason="",
                ),
            ) as authorization,
            patch("apps.subject.presentation.web.views.base.SubjectAbstractVerifyStudy.dispatch", View.dispatch),
            patch.object(SubjectFieldAuditHistoryView, "get_service", return_value=service),
        ):
            response = SubjectFieldAuditHistoryView.as_view()(
                self.request, study_id=1, subject_id=20, visit_id=30, crf_template_id=40,
            )

        self.assertEqual(response.status_code, 200)
        authorization.assert_called_once_with(
            user=self.request.user,
            permission="FIELD_AUDIT_HISTORY.VIEW",
            study_id=1,
            study_site_id=2,
            allow_study_scope=False,
            allow_site_scope=True,
        )
        self.assertEqual(service.get_field_audit_history.call_args.kwargs["event_form_binding_id"], 628)

    def test_field_audit_button_url_requires_its_own_scoped_permission(self):
        view = SubjectDetailView()
        view.request = self.request
        view.get_study_id = lambda: 1
        for allowed in (False, True):
            with self.subTest(allowed=allowed), patch(
                "apps.subject.presentation.web.views.detail.user_can_access_permission",
                return_value=allowed,
            ) as permission_check:
                url = view._build_field_audit_history_url(
                    subject_id=20,
                    site_id=2,
                    event_instance_id=30,
                    crf_template_id=40,
                    event_form_binding_id=628,
                )

                self.assertEqual(
                    url,
                    "/api/studies/1/subjects/20/events/30/forms/40/audit-history/?form=628" if allowed else "",
                )
                permission_check.assert_called_once_with(
                    self.request.user,
                    "FIELD_AUDIT_HISTORY.VIEW",
                    study_id=1,
                    site_id=2,
                )

    def test_event_history_permission_allows_reading_without_certification_permission(self):
        view = SubjectDetailView()
        view.request = self.request
        view.object = SimpleNamespace(site_id=2)
        view.get_study_id = lambda: 1
        history = [{"id": 91, "status": "REVOKED"}]
        with (
            patch(
                "apps.subject.presentation.web.views.detail.user_can_access_permission",
                side_effect=lambda _user, code, **kwargs: code == "EVENT_ATTESTATION.VIEW",
            ),
            patch(
                "apps.subject.presentation.web.views.detail.get_event_attestation_panel_for_event_instance",
                return_value={
                    "has_policies": True,
                    "visit_is_certified": False,
                    "history": history,
                    "policies": [{"policy_id": 51, "readiness": {"permission_allowed": False}}],
                },
            ),
        ):
            panel = view._build_event_attestation_panel(
                is_form_verification_mode=True,
                focused_event={"id": 30},
                subject_id=20,
            )

        self.assertEqual(panel["history"], history)
        self.assertEqual(panel["policies"], [])
