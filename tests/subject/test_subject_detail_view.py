from types import SimpleNamespace
from unittest.mock import patch

from django.contrib.auth.models import AnonymousUser
from django.template.loader import render_to_string
from django.test import RequestFactory, SimpleTestCase
from django.utils import translation

from apps.core.form_data_document import REPEAT_COUNTS_EXPORT_META_KEY
from apps.subject.presentation.web.views import SubjectDetailView
from apps.subject.presentation.web.views.detail import _field_has_reconcile_records


class SubjectDetailViewReadonlyRedirectTests(SimpleTestCase):
    def setUp(self):
        self.request_factory = RequestFactory()

    def test_user_without_crf_change_permissions_defaults_to_viewonly_first_form(self):
        view = self._build_view()
        request = self._build_request("/studies/1/subjects/1/")
        view.setup(request, study_id=1, subject_id=1)

        with patch(
            "apps.subject.presentation.web.views.detail.user_can_access_permission",
            return_value=False,
        ):
            response = view.get(request, study_id=1, subject_id=1)

        self.assertEqual(response.status_code, 302)
        self.assertEqual(
            response["Location"],
            "/studies/1/subjects/1/?mode=viewonly&event=1&form=1",
        )

    def test_user_without_crf_change_permissions_preserves_requested_focus(self):
        view = self._build_view()
        request = self._build_request("/studies/1/subjects/1/?event=2&form=5")
        view.setup(request, study_id=1, subject_id=1)

        with patch(
            "apps.subject.presentation.web.views.detail.user_can_access_permission",
            return_value=False,
        ):
            response = view.get(request, study_id=1, subject_id=1)

        self.assertEqual(response.status_code, 302)
        self.assertEqual(
            response["Location"],
            "/studies/1/subjects/1/?mode=viewonly&event=2&form=5",
        )

    def _build_view(self):
        view = SubjectDetailView()
        view.object = SimpleNamespace(pk=1, site_id=1)
        view.get_object = lambda: view.object
        view.get_study_id = lambda: 1
        view._build_event_navigation = lambda: [
            {
                "id": "1",
                "status": "open",
                "forms": [{"id": "1", "form_definition_id": "11"}],
                "repeat_event_instances": [],
            },
            {
                "id": "2",
                "status": "open",
                "forms": [{"id": "5", "form_definition_id": "12"}],
                "repeat_event_instances": [],
            },
        ]
        return view

    def _build_request(self, path):
        request = self.request_factory.get(path)
        request.user = SimpleNamespace(is_authenticated=True, is_superuser=False)
        return request


class SubjectDetailViewPeriodOverrideTests(SimpleTestCase):
    def test_builds_override_action_only_with_permission_and_available_period(self):
        view = SubjectDetailView()
        view.request = SimpleNamespace(user=SimpleNamespace(pk=99))
        view.get_study_id = lambda: 1
        view.period_override_service_class = _PeriodOverrideAvailabilityServiceStub
        subject = SimpleNamespace(pk=20, site_id=2)

        with patch(
            "apps.subject.presentation.web.views.detail.user_can_access_permission",
            return_value=True,
        ):
            context = view._build_period_override_context(subject=subject)

        self.assertEqual(context["current_period_no"], 1)
        self.assertEqual(context["next_period_no"], 2)
        self.assertEqual(
            context["submit_url"],
            "/studies/1/subjects/20/period-transition/override/",
        )

    def test_hides_override_action_without_permission(self):
        view = SubjectDetailView()
        view.request = SimpleNamespace(user=SimpleNamespace(pk=99))
        view.get_study_id = lambda: 1
        subject = SimpleNamespace(pk=20, site_id=2)

        with patch(
            "apps.subject.presentation.web.views.detail.user_can_access_permission",
            return_value=False,
        ):
            context = view._build_period_override_context(subject=subject)

        self.assertIsNone(context)

    @translation.override("vi")
    def test_renders_period_override_action_and_audit_warning_in_vietnamese(self):
        request = RequestFactory().get("/studies/1/subjects/20/")
        request.user = AnonymousUser()

        rendered = render_to_string(
            "subject/subject_detail.html",
            {
                "subject_obj": SimpleNamespace(
                    pk=20,
                    site=SimpleNamespace(code="SITE01"),
                    screening_code="SCR-001",
                    get_lifecycle_status_display=lambda: "Active",
                ),
                "subject_display_id": "SUBJ-001",
                "study_header_label": "Study 01",
                "auth_user": {
                    "is_superuser": False,
                    "display_name": "Demo User",
                    "username": "demo",
                    "email": "",
                },
                "back_url": "/studies/1/subjects/",
                "audit_history_url": "/audit/",
                "period_override": {
                    "current_period_no": 1,
                    "current_treatment_code": "TREATMENT_A",
                    "current_status": "active",
                    "next_period_no": 2,
                    "next_treatment_code": "TREATMENT_B",
                    "source_event_status": "in_progress",
                    "submit_url": (
                        "/studies/1/subjects/20/period-transition/override/"
                    ),
                },
                "event_navigation": [],
                "focused_forms": [],
            },
            request=request,
        )

        self.assertIn("Chuyển giai đoạn", rendered)
        self.assertIn("Kích hoạt Giai đoạn 2", rendered)
        self.assertIn(
            "Trạng thái lần thăm khám kết thúc giai đoạn hiện tại: IN_PROGRESS",
            rendered,
        )
        self.assertIn("Tồn đọng nhập liệu", rendered)
        self.assertNotIn("Activate Period 2", rendered)
        self.assertIn(
            "/studies/1/subjects/20/period-transition/override/",
            rendered,
        )


class SubjectDetailViewEventAttestationTests(SimpleTestCase):
    def setUp(self):
        self.view = SubjectDetailView()
        self.view.get_study_id = lambda: 1
        self.view.object = SimpleNamespace(site_id=2)
        permission_patcher = patch(
            "apps.subject.presentation.web.views.detail.user_can_access_permission",
            return_value=True,
        )
        self.permission_check = permission_patcher.start()
        self.addCleanup(permission_patcher.stop)

    def test_hides_attestation_policy_without_required_permission(self):
        panel = self.view._with_event_attestation_urls(
            {
                "has_policies": True,
                "policies": [
                    {
                        "policy_id": 1,
                        "readiness": {
                            "permission_allowed": False,
                            "can_submit": False,
                        },
                        "active_attestation": None,
                    }
                ],
                "history": [],
            },
            subject_id=11,
            event_instance_id=262,
        )

        self.assertFalse(panel["has_policies"])
        self.assertEqual(panel["policies"], [])

    def test_does_not_load_event_attestation_panel_outside_verification_mode(self):
        with patch(
            "apps.subject.presentation.web.views.detail.get_event_attestation_panel_for_event_instance"
        ) as panel_reader:
            panel = self.view._build_event_attestation_panel(
                is_form_verification_mode=False,
                focused_event={"id": 262},
                subject_id=11,
            )

        self.assertIsNone(panel)
        panel_reader.assert_not_called()

    def test_loads_event_attestation_panel_in_verification_mode(self):
        self.view.request = SimpleNamespace(
            user=SimpleNamespace(id=7, is_superuser=False),
        )
        source_panel = {"has_policies": False}

        with (
            patch(
                "apps.subject.presentation.web.views.detail.get_event_attestation_panel_for_event_instance",
                return_value=source_panel,
            ) as panel_reader,
            patch.object(
                self.view,
                "_with_event_attestation_urls",
                return_value=source_panel,
            ) as url_builder,
        ):
            panel = self.view._build_event_attestation_panel(
                is_form_verification_mode=True,
                focused_event={"id": 262},
                subject_id=11,
            )

        self.assertIs(panel, source_panel)
        panel_reader.assert_called_once_with(
            event_instance_id=262,
            actor_user_id=7,
            actor_is_superuser=False,
            language_code="en",
        )
        url_builder.assert_called_once_with(
            source_panel,
            subject_id=11,
            event_instance_id=262,
        )

    def test_keeps_attestation_policy_with_required_permission(self):
        panel = self.view._with_event_attestation_urls(
            {
                "has_policies": True,
                "policies": [
                    {
                        "policy_id": 1,
                        "readiness": {
                            "permission_allowed": True,
                            "can_submit": True,
                        },
                        "active_attestation": None,
                    }
                ],
                "history": [],
            },
            subject_id=11,
            event_instance_id=262,
        )

        self.assertTrue(panel["has_policies"])
        self.assertEqual(len(panel["policies"]), 1)
        self.assertEqual(
            panel["policies"][0]["submit_url"],
            "/api/studies/1/subjects/11/events/262/attestations/1/submit/",
        )

    def test_certified_visit_keeps_only_status_and_history(self):
        current_certification = {
            "id": 91,
            "status": "ACTIVE",
            "is_current_scope": True,
        }
        history = [{"id": 91, "status": "ACTIVE"}]

        panel = self.view._with_event_attestation_urls(
            {
                "has_policies": True,
                "visit_is_certified": True,
                "current_certification": current_certification,
                "policies": [{"policy_id": 1}],
                "history": history,
            },
            subject_id=11,
            event_instance_id=262,
        )

        self.assertTrue(panel["has_policies"])
        self.assertEqual(panel["policies"], [])
        self.assertEqual(panel["current_certification"], current_certification)
        self.assertEqual(panel["history"], history)

    def test_verification_viewer_keeps_history_without_attestation_permission(self):
        self.view.request = SimpleNamespace(user=SimpleNamespace(id=7, is_superuser=False))
        history = [{"id": 91, "status": "INVALIDATED"}]
        source_panel = {
            "has_policies": True,
            "visit_is_certified": False,
            "policies": [
                {
                    "policy_id": 51,
                    "readiness": {"permission_allowed": False, "can_submit": False},
                }
            ],
            "history": history,
        }

        with patch(
            "apps.subject.presentation.web.views.detail.get_event_attestation_panel_for_event_instance",
            return_value=source_panel,
        ):
            panel = self.view._build_event_attestation_panel(
                is_form_verification_mode=True,
                focused_event={"id": 262},
                subject_id=11,
            )

        self.assertFalse(panel["has_policies"])
        self.assertEqual(panel["policies"], [])
        self.assertEqual(panel["history"], history)

    def test_viewonly_loads_history_without_action_urls_even_for_authorized_signer(self):
        self.view.request = SimpleNamespace(user=SimpleNamespace(id=7, is_superuser=False))
        history = [{"id": 91, "status": "REVOKED"}]
        source_panel = {
            "has_policies": True,
            "visit_is_certified": False,
            "policies": [
                {
                    "policy_id": 51,
                    "readiness": {"permission_allowed": True, "can_submit": True},
                    "active_attestation": {"id": 91, "status": "ACTIVE"},
                }
            ],
            "history": history,
        }

        with patch(
            "apps.subject.presentation.web.views.detail.get_event_attestation_panel_for_event_instance",
            return_value=source_panel,
        ) as panel_reader:
            panel = self.view._build_event_attestation_panel(
                is_form_verification_mode=False,
                is_subject_detail_viewonly_mode=True,
                focused_event={"id": 262},
                subject_id=11,
            )

        panel_reader.assert_called_once_with(
            event_instance_id=262,
            actor_user_id=7,
            actor_is_superuser=False,
            language_code="en",
        )
        self.assertFalse(panel["has_policies"])
        self.assertEqual(panel["policies"], [])
        self.assertEqual(panel["history"], history)

    def test_certification_permission_does_not_grant_history_access(self):
        self.view.request = SimpleNamespace(user=SimpleNamespace(id=7, is_superuser=False))
        self.permission_check.return_value = False
        for viewonly in (False, True):
            with self.subTest(viewonly=viewonly):
                source_panel = {
                    "has_policies": True,
                    "visit_is_certified": False,
                    "policies": [
                        {
                            "policy_id": 51,
                            "readiness": {"permission_allowed": True, "can_submit": True},
                        }
                    ],
                    "history": [{"id": 91, "status": "INVALIDATED"}],
                }
                with patch(
                    "apps.subject.presentation.web.views.detail.get_event_attestation_panel_for_event_instance",
                    return_value=source_panel,
                ):
                    panel = self.view._build_event_attestation_panel(
                        is_form_verification_mode=not viewonly,
                        is_subject_detail_viewonly_mode=viewonly,
                        focused_event={"id": 262},
                        subject_id=11,
                    )

                self.assertEqual(panel["history"], [])
                self.assertEqual(bool(panel["policies"]), not viewonly)
                self.permission_check.assert_called_with(
                    self.view.request.user,
                    "EVENT_ATTESTATION.VIEW",
                    study_id=1,
                    site_id=2,
                )


class _PeriodOverrideAvailabilityServiceStub:
    def get_availability(self, *, subject_id):
        return SimpleNamespace(
            available=True,
            current_period_no=1,
            current_treatment_code="TREATMENT_A",
            current_status="active",
            next_period_no=2,
            next_treatment_code="TREATMENT_B",
            source_event_status="in_progress",
        )


class SubjectDetailViewChoiceOptionsTests(SimpleTestCase):
    def test_field_history_flags_require_matching_reconcile_records_for_same_field(self):
        result = _field_has_reconcile_records(
            field_template_id=12,
            query_field_template_ids_with_records={11, 14},
            validation_issue_field_template_ids_with_records={13, 15},
        )

        self.assertEqual(result, (False, False))

    def test_field_history_flags_detect_query_and_validation_issue_records_per_field(self):
        result = _field_has_reconcile_records(
            field_template_id=12,
            query_field_template_ids_with_records={12, 14},
            validation_issue_field_template_ids_with_records={12, 15},
        )

        self.assertEqual(result, (True, True))

    def test_parse_choice_options_supports_json_value_label_list(self):
        raw_options = '[{"value":"M","label":"Male"},{"value":"F","label":"Female"}]'

        result = SubjectDetailView._parse_choice_options(raw_options)

        self.assertEqual(
            result,
            [
                {"value": "M", "label": "Male"},
                {"value": "F", "label": "Female"},
            ],
        )

    def test_parse_choice_options_keeps_legacy_key_value_format(self):
        raw_options = "Male=M Female=F"

        result = SubjectDetailView._parse_choice_options(raw_options)

        self.assertEqual(
            result,
            [
                {"label": "Male", "value": "M"},
                {"label": "Female", "value": "F"},
            ],
        )

    def test_normalize_options_config_uses_value_when_static_label_is_blank(self):
        result = SubjectDetailView._normalize_options_config(
            {
                "source": "static",
                "static": [
                    {"value": "250", "label": ""},
                    {"value": "500", "label": ""},
                ],
            }
        )

        self.assertEqual(
            result["static"],
            [
                {"value": "250", "label": "250"},
                {"value": "500", "label": "500"},
            ],
        )

    def test_radio_display_value_uses_static_option_label(self):
        result = SubjectDetailView._display_value_for_control(
            raw_value="F",
            selected_values=["F"],
            options_config={
                "source": "static",
                "static": [
                    {"value": "M", "label": "Male"},
                    {"value": "F", "label": "Female"},
                ],
            },
            options=[
                {"value": "M", "label": "Male"},
                {"value": "F", "label": "Female"},
            ],
        )

        self.assertEqual(result, "Female")

    def test_checkbox_display_value_uses_static_option_labels(self):
        result = SubjectDetailView._display_value_for_control(
            raw_value="headache,nausea",
            selected_values=["headache", "nausea"],
            options_config={
                "source": "static",
                "static": [
                    {"value": "headache", "label": "Headache"},
                    {"value": "nausea", "label": "Nausea"},
                ],
            },
            options=[
                {"value": "headache", "label": "Headache"},
                {"value": "nausea", "label": "Nausea"},
            ],
        )

        self.assertEqual(result, "Headache, Nausea")

    def test_display_value_falls_back_to_raw_value_when_options_are_not_static(self):
        result = SubjectDetailView._display_value_for_control(
            raw_value="F",
            selected_values=["F"],
            options_config={
                "source": "lookup",
                "static": [{"value": "F", "label": "Female"}],
            },
            options=[{"value": "F", "label": "Female"}],
        )

        self.assertEqual(result, "F")

    def test_build_table_row_cells_normalizes_html_line_breaks_for_criterion_text(self):
        result = SubjectDetailView._build_table_row_cells(
            {
                "field_key": "ELIGIBILITY",
                "label": "Line 1<br>Line 2",
                "helper_text": "Help 1<br/>Help 2",
                "is_required": False,
            },
            [{"key": "criterion", "source": "label", "cell_class": ""}],
        )

        self.assertEqual(result[0]["text"], "Line 1\nLine 2")
        self.assertEqual(result[0]["helper_text"], "Help 1\nHelp 2")

    def test_repeatable_section_renders_saved_repeat_instances(self):
        view = SubjectDetailView()

        sections = view._build_form_render_sections(
            [
                {
                    "id": "11",
                    "field_key": "AETERM",
                    "label": "AE Term",
                    "display_order": 1,
                    "section_template": {
                        "id": "7",
                        "code": "ADVERSE_EVENTS",
                        "name": "Adverse Events",
                        "display_order": 1,
                        "is_repeatable": True,
                        "max_repeats": 3,
                    },
                    "ui_config": {"control_type": "text"},
                }
            ],
            entry_payload_map={
                "AETERM": "Headache",
                "AETERM__repeat_2": "Nausea",
            },
        )

        self.assertEqual(len(sections), 2)
        self.assertEqual(sections[0]["repeat_instance_index"], 1)
        self.assertEqual(sections[0]["fields"][0]["field_key"], "AETERM")
        self.assertFalse(sections[0]["can_add_repeat"])
        self.assertEqual(sections[1]["repeat_instance_index"], 2)
        self.assertEqual(sections[1]["fields"][0]["field_key"], "AETERM__repeat_2")
        self.assertEqual(sections[1]["fields"][0]["value"], "Nausea")
        self.assertTrue(sections[1]["can_add_repeat"])

    def test_repeatable_section_renders_blank_repeat_instance_from_payload_meta(self):
        view = SubjectDetailView()

        sections = view._build_form_render_sections(
            [
                {
                    "id": "11",
                    "field_key": "AETERM",
                    "label": "AE Term",
                    "display_order": 1,
                    "section_template": {
                        "id": "7",
                        "code": "ADVERSE_EVENTS",
                        "name": "Adverse Events",
                        "display_order": 1,
                        "is_repeatable": True,
                        "max_repeats": 3,
                    },
                    "ui_config": {"control_type": "text"},
                }
            ],
            entry_payload_map={
                REPEAT_COUNTS_EXPORT_META_KEY: {"ADVERSE_EVENTS": 2},
                "AETERM": "Headache",
            },
        )

        self.assertEqual(len(sections), 2)
        self.assertEqual(sections[1]["repeat_instance_index"], 2)
        self.assertEqual(sections[1]["fields"][0]["field_key"], "AETERM__repeat_2")
        self.assertEqual(sections[1]["fields"][0]["display_value"], "")

    def test_extract_entry_payload_map_flattens_canonical_date_values(self):
        payload = SubjectDetailView._extract_entry_payload_map(
            """
            {
                "format": "edc.form_data.v1",
                "groups": {
                    "DEMOGRAPHICS": {
                        "kind": "single",
                        "items": {
                            "AGE": "66",
                            "DOB": "1960-05-25",
                            "ICF_DATE": "2026-05-25",
                            "SEX": "M"
                        }
                    }
                }
            }
            """
        )

        self.assertEqual(payload["DOB"], "1960-05-25")
        self.assertEqual(payload["ICF_DATE"], "2026-05-25")

    def test_repeat_table_section_groups_repeat_instances_as_rows(self):
        view = SubjectDetailView()

        sections = view._build_form_render_sections(
            [
                {
                    "id": "11",
                    "field_key": "MED_NAME",
                    "label": "Medication",
                    "display_order": 1,
                    "section_template": {
                        "id": "7",
                        "code": "MEDICATION_HISTORY",
                        "name": "Medication History",
                        "display_order": 1,
                        "is_repeatable": True,
                        "max_repeats": 3,
                        "layout_config": {
                            "layout_type": "repeat_table",
                            "custom_layout_schema": {"show_row_number": True},
                        },
                    },
                    "ui_config": {"control_type": "text"},
                },
                {
                    "id": "12",
                    "field_key": "MED_REASON",
                    "label": "Reason",
                    "display_order": 2,
                    "section_template": {
                        "id": "7",
                        "code": "MEDICATION_HISTORY",
                        "name": "Medication History",
                        "display_order": 1,
                        "is_repeatable": True,
                        "max_repeats": 3,
                        "layout_config": {
                            "layout_type": "repeat_table",
                            "custom_layout_schema": {"show_row_number": True},
                        },
                    },
                    "ui_config": {"control_type": "text"},
                },
            ],
            entry_payload_map={
                "MED_NAME": "Paracetamol",
                "MED_REASON": "Pain",
                "MED_NAME__repeat_2": "Aspirin",
                "MED_REASON__repeat_2": "Fever",
            },
        )

        self.assertEqual(len(sections), 1)
        self.assertEqual(sections[0]["layout_type"], "repeat_table")
        self.assertTrue(sections[0]["can_add_repeat"])
        self.assertEqual(len(sections[0]["repeat_table_rows"]), 2)
        self.assertEqual(sections[0]["repeat_table_rows"][0]["fields"][0]["field_key"], "MED_NAME")
        self.assertEqual(
            sections[0]["repeat_table_rows"][1]["fields"][0]["field_key"],
            "MED_NAME__repeat_2",
        )
        self.assertEqual(sections[0]["repeat_table_rows"][1]["fields"][1]["value"], "Fever")

    def test_date_text_and_datetime_text_control_types_are_supported(self):
        view = SubjectDetailView()

        self.assertEqual(view._normalize_control_type("DATE_TEXT"), "date_text")
        self.assertEqual(view._normalize_control_type("DATETIME_TEXT"), "datetime_text")
        self.assertEqual(view._normalize_control_type("TIME"), "time")
        self.assertEqual(view._normalize_control_type("time_picker"), "time")

    def test_field_render_resolves_time_control_template(self):
        rendered = render_to_string(
            "subject/components/_field_render.html",
            {
                "field": {
                    "id": 12,
                    "field_key": "VISIT_TIME",
                    "label": "Visit Time",
                    "control_type": "TIME",
                    "value": "08:30:00",
                    "is_required": True,
                },
            },
        )

        self.assertIn('class="subject-date-text"', rendered)
        self.assertIn("subject-date-text__input", rendered)
        self.assertIn('type="time"', rendered)
        self.assertIn('name="VISIT_TIME"', rendered)
        self.assertIn("data-dateandtime-input", rendered)
        self.assertIn("data-dateandtime-time", rendered)
        self.assertIn('data-dateandtime-kind="time"', rendered)
        self.assertIn('data-submitted-diff-control="time"', rendered)
        self.assertIn("data-standalone-time-input", rendered)
        self.assertIn('value="08:30"', rendered)
        self.assertNotIn("\n       readonly", rendered)

    def test_time_control_does_not_render_invalid_html_time_value(self):
        rendered = render_to_string(
            "subject/components/_field_render.html",
            {
                "field": {
                    "id": 12,
                    "field_key": "VISIT_TIME",
                    "label": "Visit Time",
                    "control_type": "TIME",
                    "value": "3232-",
                    "is_required": False,
                },
            },
        )

        self.assertIn('type="time"', rendered)
        self.assertIn('value=""', rendered)

    def test_field_render_resolves_select2_control_template(self):
        rendered = render_to_string(
            "subject/components/_field_render.html",
            {
                "field": {
                    "id": 14,
                    "field_key": "HOSPITAL",
                    "label": "Hospital",
                    "control_type": "SELECT2",
                    "value": "HOSPITAL_A",
                    "display_value": "Hospital A",
                    "lookup_key": "hospital",
                    "options_config": {"source": "lookup", "lookup": "hospital"},
                    "is_required": False,
                },
                "shared_study_selected_id": 31,
                "shared_site_selected_id": 41,
            },
        )

        self.assertIn('name="HOSPITAL"', rendered)
        self.assertIn('value="HOSPITAL_A"', rendered)
        self.assertIn('value="Hospital A"', rendered)
        self.assertIn("data-field-lookup-value-input", rendered)
        self.assertIn("data-field-lookup-label-input", rendered)
        self.assertIn('data-field-lookup-key="hospital"', rendered)
        self.assertIn("study_id=31", rendered)
        self.assertIn("study_site_id=41", rendered)
        self.assertIn('data-submitted-diff-control="select2"', rendered)
        self.assertNotIn("Unsupported control type", rendered)

    def test_field_render_resolves_static_select2_options(self):
        rendered = render_to_string(
            "subject/components/_field_render.html",
            {
                "field": {
                    "id": 150,
                    "field_key": "ECG_PKPD_RATE",
                    "label": "Sampling Rate (Frequency)",
                    "control_type": "SELECT2",
                    "value": "250",
                    "display_value": "250",
                    "lookup_key": "",
                    "options_config": {"source": "static"},
                    "options": [
                        {"value": "250", "label": "250"},
                        {"value": "500", "label": "500"},
                        {"value": "1000", "label": "1000"},
                    ],
                    "is_required": False,
                },
                "shared_study_selected_id": 1,
                "shared_site_selected_id": 1,
            },
        )

        self.assertIn('name="ECG_PKPD_RATE"', rendered)
        self.assertIn('value="250"', rendered)
        self.assertIn('data-submitted-diff-control="select2"', rendered)
        self.assertIn('id="field-lookup-options-150"', rendered)
        self.assertIn('<option value="250" data-lookup-value="250"></option>', rendered)
        self.assertIn('<option value="500" data-lookup-value="500"></option>', rendered)
        self.assertIn('<option value="1000" data-lookup-value="1000"></option>', rendered)
        self.assertNotIn("Unsupported control type", rendered)

    def test_number_control_renders_range_and_precision_attrs(self):
        rendered = render_to_string(
            "subject/components/_field_render.html",
            {
                "field": {
                    "id": 13,
                    "field_key": "WEIGHT",
                    "label": "Weight",
                    "control_type": "NUMBER",
                    "range_min": "-10.5",
                    "range_max": "120.25",
                    "precision": 2,
                    "value": "72.345",
                    "is_required": True,
                },
            },
        )

        self.assertIn('data-validator-type="number"', rendered)
        self.assertIn('data-range-min="-10.5"', rendered)
        self.assertIn('data-range-max="120.25"', rendered)
        self.assertIn('data-precision="2"', rendered)
        self.assertIn('inputmode="decimal"', rendered)

    def test_field_query_indicator_hides_history_icons_while_current_items_exist(self):
        rendered = render_to_string(
            "subject/components/_field_query_indicator.html",
            {
                "field": {
                    "id": 1,
                    "field_key": "AGE",
                    "label": "Age",
                    "value": "-1",
                    "display_value": "-1",
                    "active_query_id": 99,
                    "has_query_history": True,
                    "query_messages": [],
                    "closed_query_histories": [],
                    "validation_issue_count": 1,
                    "validation_issues": [
                        {
                            "id": 7,
                            "message": "Out of range",
                            "severity": "major",
                            "status": "OPEN",
                            "created_at": "2026-06-17 12:00",
                        }
                    ],
                    "has_validation_issue_history": True,
                }
            },
        )

        self.assertIn('title="Current Query"', rendered)
        self.assertIn('title="Validation Issue"', rendered)
        self.assertNotIn('title="Query History"', rendered)
        self.assertNotIn('title="Validation Issue History"', rendered)

    def test_field_query_indicator_preserves_validation_issue_failed_value_snapshot(self):
        rendered = render_to_string(
            "subject/components/_field_query_indicator.html",
            {
                "field": {
                    "id": 1,
                    "field_key": "AGE",
                    "label": "Age",
                    "value": "19",
                    "display_value": "19",
                    "active_query_id": None,
                    "has_query_history": False,
                    "query_messages": [],
                    "closed_query_histories": [
                        {
                            "dataquery_id": "validation_issue_7",
                            "status": "ACKNOWLEDGED",
                            "label": "Validation Issue #7",
                            "value_snapshot": "8",
                            "opened_at": "2026-06-17 12:00",
                            "closed_at": "2026-06-17 12:05",
                            "messages": [],
                        }
                    ],
                    "validation_issue_count": 1,
                    "validation_issues": [
                        {
                            "id": 7,
                            "message": "Out of range",
                            "failed_value_display": "8",
                            "severity": "major",
                            "status": "OPEN",
                            "created_at": "2026-06-17 12:00",
                        }
                    ],
                    "has_validation_issue_history": True,
                }
            },
        )

        self.assertIn('data-issue-failed-value="8"', rendered)
        self.assertIn('data-history-value="8"', rendered)


class SubjectDetailPageEntryFooterTests(SimpleTestCase):
    def _render_footer(self, **overrides):
        context = {
            "focused_event": {"id": 29, "is_repeating": False},
            "focused_form": {"id": 1},
            "event_file_import_url": "",
            "event_file_preview_url": "",
            "has_event_instance_files": False,
            "is_page_edit_locked": False,
            "is_viewing_submitted_version": False,
            "is_focused_render_draft_version": False,
            "datacapture_save_url": "/datacapture/save/",
            "can_show_datacapture_entry_actions": True,
            "workflow_action_trigger_url": "",
            "request": SimpleNamespace(get_full_path="/studies/1/subjects/20/?event=29"),
        }
        context.update(overrides)
        return render_to_string("subject/includes/subject_detail_page_entry_footer.html", context)

    def test_event_file_import_stays_enabled_when_form_page_is_locked(self):
        rendered = self._render_footer(
            event_file_import_url="/studies/1/subjects/3/events/29/files/import/",
            is_page_edit_locked=True,
            can_show_datacapture_entry_actions=False,
        )

        self.assertIn("data-eventinstance-file-import-trigger", rendered)
        self.assertNotIn("data-eventinstance-file-import-trigger disabled", rendered)
        self.assertNotIn('aria-disabled="true"', rendered)

    def test_page_entry_actions_render_when_capture_actions_are_allowed(self):
        rendered = self._render_footer(can_show_datacapture_entry_actions=True)

        self.assertIn("data-datacapture-save", rendered)
        self.assertIn("data-datacapture-reset", rendered)
        self.assertIn("data-datacapture-submit", rendered)

    def test_page_entry_actions_are_hidden_when_capture_actions_are_blocked(self):
        rendered = self._render_footer(can_show_datacapture_entry_actions=False)

        self.assertNotIn("data-datacapture-save", rendered)
        self.assertNotIn("data-datacapture-reset", rendered)
        self.assertNotIn("data-datacapture-submit", rendered)
        self.assertNotIn(">Save<", rendered)
        self.assertNotIn(">Reset<", rendered)
        self.assertNotIn(">Submit for Review<", rendered)

    def test_trigger_workflow_action_is_not_rendered_in_detail_footer(self):
        rendered = self._render_footer(
            workflow_action_trigger_url="/studies/1/subjects/20/events/60/trigger-workflow/",
            can_show_datacapture_entry_actions=False,
        )

        self.assertNotIn("Trigger Workflow", rendered)
        self.assertNotIn("/studies/1/subjects/20/events/60/trigger-workflow/", rendered)


class SubjectDetailPageEntryMainTests(SimpleTestCase):
    def test_form_render_header_uses_runtime_display_label(self):
        rendered = render_to_string(
            "subject/components/_form_render.html",
            {
                "focused_form": {"title": "AE #1 — acxc"},
                "focused_page_status": "submitted",
                "focused_event": {"name": "Screening"},
                "form_render_sections": [{"title": "Section A", "fields": []}],
                "can_add_repeat_sections": False,
            },
        )

        self.assertIn("AE #1 — acxc", rendered)
        self.assertIn("(SUBMITTED)", rendered)
        self.assertNotIn("Adverse Event Log", rendered)

    def test_form_render_placeholder_uses_runtime_display_label(self):
        rendered = render_to_string(
            "subject/components/_form_render.html",
            {
                "focused_form": {"title": "AE #1 — acxc"},
                "focused_page_status": "",
                "focused_event": {"name": "Screening"},
                "form_render_sections": [],
                "can_add_repeat_sections": False,
            },
        )

        self.assertIn("AE #1 — acxc", rendered)
        self.assertNotIn("Adverse Event Log", rendered)

    def test_radio_control_renders_clear_button_after_options(self):
        rendered = render_to_string(
            "subject/components/controls/_radio_control.html",
            {
                "choice_list_class": "subject-form-field-card__choice-list",
                "field": {
                    "field_key": "SEX",
                    "value": "F",
                    "options": [
                        {"value": "M", "label": "Male"},
                        {"value": "F", "label": "Female"},
                    ],
                },
                "is_page_edit_locked": False,
            },
        )

        self.assertIn('data-radio-clear', rendered)
        self.assertIn('type="button"', rendered)
        self.assertIn("Clear", rendered)
        self.assertLess(rendered.index("Female"), rendered.index("data-radio-clear"))
        self.assertNotIn('data-radio-clear disabled', rendered)

    def test_radio_control_clear_button_is_disabled_when_page_is_locked(self):
        rendered = render_to_string(
            "subject/components/controls/_radio_control.html",
            {
                "choice_list_class": "subject-form-field-card__choice-list",
                "field": {
                    "field_key": "SEX",
                    "value": "F",
                    "options": [
                        {"value": "M", "label": "Male"},
                        {"value": "F", "label": "Female"},
                    ],
                },
                "is_page_edit_locked": True,
            },
        )

        self.assertIn("data-radio-clear", rendered)
        self.assertIn("disabled", rendered)
        self.assertIn('aria-disabled="true"', rendered)

    def test_date_text_control_renders_locale_mask_and_hidden_value(self):
        rendered = render_to_string(
            "subject/components/controls/_date_text_control.html",
            {
                "LANGUAGE_CODE": "vi",
                "field": {
                    "field_key": "VISIT_DATE",
                    "label": "Visit Date",
                    "value": "2026-02-12",
                    "date_day": "12",
                    "date_month": "2",
                    "date_year": "2026",
                    "is_required": True,
                },
            },
        )

        self.assertIn("data-date-text-composite-input", rendered)
        self.assertIn('data-date-text-kind="date"', rendered)
        self.assertIn('data-date-text-locale="vi"', rendered)
        self.assertIn('placeholder="dd/MM/yyyy"', rendered)
        self.assertIn('value="2026-02-12"', rendered)

    def test_datetime_text_control_renders_en_locale_mask(self):
        rendered = render_to_string(
            "subject/components/controls/_datetime_text_control.html",
            {
                "LANGUAGE_CODE": "en",
                "field": {
                    "field_key": "VISIT_AT",
                    "label": "Visit At",
                    "value": "2026-12-02 09:30:00",
                    "date_day": "2",
                    "date_month": "12",
                    "date_year": "2026",
                    "date_time": "09:30",
                    "is_required": False,
                },
            },
        )

        self.assertIn("data-date-text-composite-input", rendered)
        self.assertIn('data-date-text-kind="datetime"', rendered)
        self.assertIn('data-date-text-locale="en"', rendered)
        self.assertIn('placeholder="MM/dd/yyyy HH:mm"', rendered)
        self.assertIn('value="2026-12-02 09:30:00"', rendered)

    def test_field_render_resolves_date_text_control_template(self):
        rendered = render_to_string(
            "subject/components/_field_render.html",
            {
                "LANGUAGE_CODE": "vi",
                "field": {
                    "id": 11,
                    "field_key": "VISIT_DATE",
                    "label": "Visit Date",
                    "control_type": "date_text",
                    "value": "2026-02-12",
                    "date_day": "12",
                    "date_month": "2",
                    "date_year": "2026",
                },
            },
        )

        self.assertIn("data-date-text-input", rendered)
        self.assertIn('data-date-text-kind="date"', rendered)

    def test_date_picker_control_uses_native_date_input(self):
        rendered = render_to_string(
            "subject/components/controls/_date_picker_control.html",
            {
                "LANGUAGE_CODE": "vi",
                "field": {
                    "field_key": "VISIT_DATE",
                    "label": "Visit Date",
                    "value": "2026-02-12",
                    "date_day": "12",
                    "date_month": "2",
                    "date_year": "2026",
                },
            },
        )

        self.assertIn("data-dateandtime-input", rendered)
        self.assertIn("data-dateandtime-control", rendered)
        self.assertIn("data-dateandtime-date", rendered)
        self.assertIn('data-dateandtime-kind="date"', rendered)
        self.assertIn('data-dateandtime-locale="vi"', rendered)
        self.assertIn('type="date"', rendered)
        self.assertIn('lang="vi"', rendered)
        self.assertIn('value="2026-02-12"', rendered)
        self.assertNotIn("subject-date-picker__part", rendered)

    def test_datetime_control_uses_native_date_and_time_inputs(self):
        rendered = render_to_string(
            "subject/components/controls/_datetime_control.html",
            {
                "LANGUAGE_CODE": "en",
                "field": {
                    "field_key": "VISIT_AT",
                    "label": "Visit At",
                    "value": "2026-12-02 09:30:00",
                    "date_day": "2",
                    "date_month": "12",
                    "date_year": "2026",
                    "date_time": "09:30",
                },
            },
        )

        self.assertIn("data-dateandtime-input", rendered)
        self.assertIn("data-dateandtime-control", rendered)
        self.assertIn("data-dateandtime-date", rendered)
        self.assertIn("data-dateandtime-time", rendered)
        self.assertIn('data-dateandtime-kind="datetime"', rendered)
        self.assertIn('data-dateandtime-locale="en"', rendered)
        self.assertIn('type="date"', rendered)
        self.assertIn('type="time"', rendered)
        self.assertIn('lang="en"', rendered)
        self.assertIn('value="2026-12-02"', rendered)
        self.assertIn('value="09:30"', rendered)
        self.assertNotIn("subject-date-picker__part", rendered)

    def test_repeat_table_section_renders_headers_rows_and_add_button(self):
        rendered = render_to_string(
            "subject/components/_section_render.html",
            {
                "hide_section_title": False,
                "can_add_repeat_sections": True,
                "section": {
                    "id": "7",
                    "title": "Medication History",
                    "layout_type": "repeat_table",
                    "show_section_header": True,
                    "repeat_instance_index": 1,
                    "current_repeats": 1,
                    "max_repeats": 3,
                    "can_add_repeat": True,
                    "repeat_table_layout": {
                        "show_table_header": True,
                        "show_row_number": True,
                        "row_number_label": "STT",
                        "row_number_width": "56px",
                    },
                    "fields": [
                        {
                            "id": 11,
                            "field_key": "MED_NAME",
                            "label": "Medication",
                            "control_type": "text",
                            "is_required": False,
                        }
                    ],
                    "repeat_table_rows": [
                        {
                            "repeat_instance_index": 1,
                            "fields": [
                                {
                                    "id": 11,
                                    "field_key": "MED_NAME",
                                    "label": "Medication",
                                    "control_type": "text",
                                    "value": "",
                                }
                            ],
                        }
                    ],
                },
            },
        )

        self.assertIn("Medication History", rendered)
        self.assertIn("Medication", rendered)
        self.assertIn("data-repeat-table-body", rendered)
        self.assertIn("data-repeat-table-row", rendered)
        self.assertIn("data-repeat-table-row-delete", rendered)
        self.assertIn("images/datacapture/delete.svg", rendered)
        self.assertIn("data-repeat-section-add", rendered)

    def test_repeatable_section_add_button_renders_when_below_max_repeats(self):
        rendered = render_to_string(
            "subject/includes/subject_detail_page_entry_main.html",
            {
                "focused_event": {"id": 1},
                "focused_form": {"id": 6, "title": "Adverse Events"},
                "focused_render_entry": {"id": 99},
                "focused_page_status": "in_progress",
                "datacapture_save_url": "/api/save/",
                "datacapture_submit_url": "/api/submit/",
                "is_viewing_submitted_version": False,
                "is_page_edit_locked": False,
                "form_render_sections": [
                    {
                        "id": "7",
                        "title": "Adverse Events",
                        "layout_type": "grid",
                        "repeat_instance_index": 1,
                        "current_repeats": 1,
                        "max_repeats": 3,
                        "is_repeatable": True,
                        "can_add_repeat": True,
                        "fields": [
                            {
                                "id": 11,
                                "field_key": "AETERM",
                                "label": "AE Term",
                                "control_type": "text",
                                "value": "",
                            },
                        ],
                    }
                ],
            },
        )

        self.assertIn("data-repeat-section-add", rendered)
        self.assertIn("data-repeat-section-delete", rendered)
        self.assertIn("Delete Item", rendered)
        self.assertIn("Thêm Adverse Events", rendered)
        self.assertIn('data-section-template-id="7"', rendered)
        self.assertIn('data-max-repeats="3"', rendered)

    def test_section_render_sorts_fields_by_display_order(self):
        rendered = render_to_string(
            "subject/components/_section_render.html",
            {
                "hide_section_title": False,
                "section": {
                    "id": "7",
                    "title": "Vitals",
                    "layout_type": "grid",
                    "show_section_header": True,
                    "fields": [
                        {
                            "id": 12,
                            "field_key": "SECOND",
                            "label": "Second",
                            "display_order": 2,
                            "control_type": "text",
                        },
                        {
                            "id": 11,
                            "field_key": "FIRST",
                            "label": "First",
                            "display_order": 1,
                            "control_type": "text",
                        },
                    ],
                },
            },
        )

        self.assertLess(rendered.index('data-field-key="FIRST"'), rendered.index('data-field-key="SECOND"'))

    def test_validation_issue_field_uses_separate_state_class_from_open_query(self):
        rendered = render_to_string(
            "subject/components/_section_render.html",
            {
                "hide_section_title": False,
                "section": {
                    "id": "7",
                    "title": "Demographics",
                    "layout_type": "grid",
                    "show_section_header": True,
                    "fields": [
                        {
                            "id": 11,
                            "field_key": "DOB",
                            "label": "Date of Birth",
                            "control_type": "date",
                            "value": "2028-02-01",
                            "display_value": "01/02/2028",
                            "date_day": "01",
                            "date_month": "02",
                            "date_year": "2028",
                            "validation_issue_count": 1,
                            "validation_issues": [
                                {
                                    "id": 501,
                                    "message": "DOB is in the future.",
                                    "mode": "SOFT",
                                    "severity": "WARNING",
                                    "status": "open",
                                }
                            ],
                        },
                    ],
                },
            },
        )

        self.assertIn("subject-form-field--has-validation-issue", rendered)
        self.assertNotIn("subject-form-field--has-open-query", rendered)
        self.assertIn("data-validation-issue-modal-trigger", rendered)

    def test_table_section_render_sorts_fields_by_display_order(self):
        rendered = render_to_string(
            "subject/components/_section_table_render.html",
            {
                "hide_section_title": False,
                "section": {
                    "id": "7",
                    "title": "Eligibility",
                    "show_section_header": True,
                    "table_layout": {
                        "response_direction": "horizontal",
                        "show_table_header": False,
                        "columns": [{"label": "Question"}, {"label": "Response"}],
                    },
                    "fields": [
                        {
                            "id": 12,
                            "field_key": "SECOND",
                            "label": "Second",
                            "display_order": 2,
                            "control_type": "text",
                            "table_row_cells": [{"kind": "text", "text": "Second"}],
                        },
                        {
                            "id": 11,
                            "field_key": "FIRST",
                            "label": "First",
                            "display_order": 1,
                            "control_type": "text",
                            "table_row_cells": [{"kind": "text", "text": "First"}],
                        },
                    ],
                },
            },
        )

        self.assertLess(rendered.index('data-field-key="FIRST"'), rendered.index('data-field-key="SECOND"'))

    def test_table_section_render_converts_multiline_criterion_text_to_br(self):
        rendered = render_to_string(
            "subject/components/_field_table_row_render.html",
            {
                "section": {"table_layout": {"response_direction": "horizontal"}},
                "field": {
                    "field_key": "ELIGIBILITY",
                    "control_type": "text",
                    "table_row_cells": [
                        {
                            "kind": "text",
                            "source": "label",
                            "text": "Line 1\nLine 2",
                            "show_required": False,
                            "helper_text": "Help 1\nHelp 2",
                            "cell_class": "subject-form-table-row__cell--criterion",
                        }
                    ],
                },
            },
        )

        self.assertIn("Line 1<br>Line 2", rendered)
        self.assertIn("Help 1<br>Help 2", rendered)

    def test_repeat_table_render_sorts_headers_and_row_fields_by_display_order(self):
        rendered = render_to_string(
            "subject/components/_section_repeat_table_render.html",
            {
                "can_add_repeat_sections": False,
                "hide_section_title": False,
                "section": {
                    "id": "7",
                    "title": "Medication History",
                    "show_section_header": True,
                    "repeat_table_layout": {
                        "show_table_header": True,
                        "show_row_number": False,
                    },
                    "fields": [
                        {
                            "id": 12,
                            "field_key": "SECOND",
                            "label": "Second",
                            "display_order": 2,
                            "control_type": "text",
                        },
                        {
                            "id": 11,
                            "field_key": "FIRST",
                            "label": "First",
                            "display_order": 1,
                            "control_type": "text",
                        },
                    ],
                    "repeat_table_rows": [
                        {
                            "repeat_instance_index": 1,
                            "fields": [
                                {
                                    "id": 12,
                                    "field_key": "SECOND",
                                    "label": "Second",
                                    "display_order": 2,
                                    "control_type": "text",
                                },
                                {
                                    "id": 11,
                                    "field_key": "FIRST",
                                    "label": "First",
                                    "display_order": 1,
                                    "control_type": "text",
                                },
                            ],
                        }
                    ],
                },
            },
        )

        self.assertLess(rendered.index("First"), rendered.index("Second"))
        self.assertLess(rendered.index('data-field-key="FIRST"'), rendered.index('data-field-key="SECOND"'))

    def test_subject_detail_loads_sidebar_scroll_script_for_page_entry_form(self):
        rendered = render_to_string(
            "subject/subject_detail.html",
            {
                "focused_forms": [{"id": 6, "title": "Vitals", "focus_url": "/subjects/1/?event=1&form=6"}],
                "event_navigation": [
                    {
                        "id": 1,
                        "name": "Visit 1",
                        "status": "open",
                        "focus_url": "/subjects/1/?event=1",
                        "is_repeating": False,
                        "forms": [
                            {
                                "id": 6,
                                "title": "Vitals",
                                "focus_url": "/subjects/1/?event=1&form=6",
                            }
                        ],
                    }
                ],
                "focused_event": {"id": 1},
                "focused_form": {"id": 6, "title": "Vitals"},
                "focused_render_entry": {"id": 99},
                "focused_page_status": "in_progress",
                "datacapture_save_url": "/api/save/",
                "datacapture_submit_url": "/api/submit/",
                "is_form_verification_mode": False,
                "is_subject_detail_viewonly_mode": False,
                "is_viewing_submitted_version": False,
                "is_page_edit_locked": False,
                "form_render_sections": [],
                "current_data_values": {},
                "previous_data_values": None,
                "previous_submitted_entry_values": {},
                "reason_required_field_keys": [],
                "page_entry_has_open_queries": False,
                "subject_display_id": "SUBJ-001",
                "subject_obj": {"site": {"code": "SITE-01"}, "screening_code": "SCR-01"},
                "study_header_label": "Study A",
                "back_url": "/subjects/",
                "auth_user": {"is_superuser": False, "display_name": "Demo User", "username": "demo", "email": ""},
                "shared_study_selected_id": 1,
                "shared_study_select_default": "Study A",
                "shared_study_select_options": [],
                "shared_study_cookies_key": "study",
                "shared_site_select_default": "Site 01",
                "shared_site_select_options": [],
                "shared_site_cookies_key": "site",
                "shared_language_select_options": [],
                "layout_nav_key": "",
                "layout_show_breadcrumb_trail": False,
                "layout_detail_meta_items": [],
            },
        )

        self.assertIn("subject/js/subject_detail_sidebar_scroll.js", rendered)
        self.assertIn("subject/js/subject_detail_sidebar_resize.js", rendered)
        self.assertIn("data-subject-sidebar-resizer", rendered)
        self.assertIn('role="separator"', rendered)
        self.assertIn('class="subject-detail-sidebar__child is-active"', rendered)

    def test_subject_detail_marks_sidebar_form_tone_classes(self):
        rendered = render_to_string(
            "subject/subject_detail.html",
            {
                "focused_forms": [{"id": 6, "title": "Vitals", "focus_url": "/subjects/1/?event=1&form=6"}],
                "event_navigation": [
                    {
                        "id": 1,
                        "name": "Visit 1",
                        "status": "open",
                        "focus_url": "/subjects/1/?event=1",
                        "is_repeating": False,
                        "forms": [
                            {
                                "id": 6,
                                "title": "Vitals",
                                "focus_url": "/subjects/1/?event=1&form=6",
                                "sidebar_tone": "success",
                            },
                            {
                                "id": 7,
                                "title": "Lab",
                                "focus_url": "/subjects/1/?event=1&form=7",
                                "sidebar_tone": "danger",
                            },
                        ],
                    }
                ],
                "focused_event": {"id": 1},
                "focused_form": {"id": 6, "title": "Vitals"},
                "focused_render_entry": {"id": 99},
                "focused_page_status": "in_progress",
                "datacapture_save_url": "/api/save/",
                "datacapture_submit_url": "/api/submit/",
                "is_form_verification_mode": False,
                "is_subject_detail_viewonly_mode": False,
                "is_viewing_submitted_version": False,
                "is_page_edit_locked": False,
                "form_render_sections": [],
                "current_data_values": {},
                "previous_data_values": None,
                "previous_submitted_entry_values": {},
                "reason_required_field_keys": [],
                "page_entry_has_open_queries": False,
                "subject_display_id": "SUBJ-001",
                "subject_obj": {"site": {"code": "SITE-01"}, "screening_code": "SCR-01"},
                "study_header_label": "Study A",
                "back_url": "/subjects/",
                "auth_user": {"is_superuser": False, "display_name": "Demo User", "username": "demo", "email": ""},
                "shared_study_selected_id": 1,
                "shared_study_select_default": "Study A",
                "shared_study_select_options": [],
                "shared_study_cookies_key": "study",
                "shared_site_select_default": "Site 01",
                "shared_site_select_options": [],
                "shared_site_cookies_key": "site",
                "shared_language_select_options": [],
                "layout_nav_key": "",
                "layout_show_breadcrumb_trail": False,
                "layout_detail_meta_items": [],
            },
        )

        self.assertIn("subject-detail-sidebar__child is-active subject-detail-sidebar__child--success", rendered)
        self.assertIn("subject-detail-sidebar__child subject-detail-sidebar__child--danger", rendered)

    def test_subject_detail_marks_repeating_event_group_active_for_sidebar_scroll(self):
        rendered = render_to_string(
            "subject/subject_detail.html",
            {
                "focused_forms": [{"id": 6, "title": "Vitals", "focus_url": "/subjects/1/?event=2&form=6"}],
                "event_navigation": [
                    {
                        "id": "2",
                        "event_definition_id": "20",
                        "name": "Unscheduled Visit",
                        "status": "open",
                        "focus_url": "/subjects/1/?event=2",
                        "is_repeating": True,
                        "forms": [
                            {
                                "id": 6,
                                "title": "Vitals",
                                "focus_url": "/subjects/1/?event=2&form=6",
                            }
                        ],
                        "repeat_event_instances": [],
                    }
                ],
                "focused_event": {"id": "2", "event_definition_id": "20"},
                "focused_form": {"id": 6, "title": "Vitals"},
                "focused_render_entry": {"id": 99},
                "focused_page_status": "in_progress",
                "datacapture_save_url": "/api/save/",
                "datacapture_submit_url": "/api/submit/",
                "is_form_verification_mode": False,
                "is_subject_detail_viewonly_mode": False,
                "is_viewing_submitted_version": False,
                "is_page_edit_locked": False,
                "form_render_sections": [],
                "current_data_values": {},
                "previous_data_values": None,
                "previous_submitted_entry_values": {},
                "reason_required_field_keys": [],
                "page_entry_has_open_queries": False,
                "subject_display_id": "SUBJ-001",
                "subject_obj": {"site": {"code": "SITE-01"}, "screening_code": "SCR-01"},
                "study_header_label": "Study A",
                "back_url": "/subjects/",
                "auth_user": {"is_superuser": False, "display_name": "Demo User", "username": "demo", "email": ""},
                "shared_study_selected_id": 1,
                "shared_study_select_default": "Study A",
                "shared_study_select_options": [],
                "shared_study_cookies_key": "study",
                "shared_site_select_default": "Site 01",
                "shared_site_select_options": [],
                "shared_site_cookies_key": "site",
                "shared_language_select_options": [],
                "layout_nav_key": "",
                "layout_show_breadcrumb_trail": False,
                "layout_detail_meta_items": [],
            },
        )

        self.assertIn("subject/js/subject_detail_sidebar_scroll.js", rendered)
        self.assertIn('class="subject-detail-sidebar__group is-active"', rendered)

    def test_page_entry_marks_field_with_open_query_and_renders_current_query_modal(self):
        rendered = render_to_string(
            "subject/includes/subject_detail_page_entry_main.html",
            {
                "LANGUAGE_CODE": "en",
                "focused_event": {"id": 1},
                "focused_form": {"id": 6, "title": "Vitals"},
                "focused_render_entry": {"id": 99},
                "focused_page_status": "submitted",
                "datacapture_save_url": "/api/save/",
                "datacapture_submit_url": "/api/submit/",
                "datacapture_delete_draft_url": "/api/delete-draft/",
                "datacapture_save_confirm_message": "",
                "datacapture_delete_draft_confirm_message": "",
                "is_viewing_submitted_version": False,
                "is_page_edit_locked": False,
                "page_entry_has_open_queries": True,
                "form_verification_query_thread_url": "/api/query-thread/",
                "form_render_sections": [
                    {
                        "layout_type": "grid",
                        "fields": [
                            {
                                "id": 11,
                                "field_key": "field_11",
                                "label": "Heart Rate",
                                "control_type": "text",
                                "value": "72",
                                "display_value": "72 bpm",
                                "active_query_id": 101,
                                "query_thread_badge_count": 2,
                                "query_messages": [
                                    {
                                        "dataquery_id": 101,
                                        "text": "Please confirm value",
                                        "status": "comment",
                                        "opened_by": "Reviewer",
                                        "opened_at": "05/18/2026 10:00",
                                    },
                                ],
                            },
                        ],
                    },
                ],
            },
        )

        self.assertIn("subject-form-field--has-open-query", rendered)
        self.assertIn("data-query-thread-modal-trigger", rendered)
        self.assertIn('data-active-query-id="101"', rendered)
        self.assertIn("images/datacapture/message.svg", rendered)
        self.assertIn("data-query-thread-badge", rendered)
        self.assertIn('data-query-can-respond="true"', rendered)
        self.assertIn(">2</span>", rendered)
        self.assertIn('data-field-value="72 bpm"', rendered)
        self.assertIn("data-query-message-source", rendered)
        self.assertIn('data-message-text="Please confirm value"', rendered)
        self.assertIn("data-query-modal", rendered)
        self.assertIn('data-query-thread-url="/api/query-thread/"', rendered)

    def test_acknowledged_validation_issue_history_renders_readonly_modal(self):
        rendered = render_to_string(
            "subject/includes/subject_detail_page_entry_main.html",
            {
                "LANGUAGE_CODE": "en",
                "focused_event": {"id": 1},
                "focused_form": {"id": 6, "title": "Vitals"},
                "focused_render_entry": {"id": 99},
                "focused_page_status": "submitted",
                "is_viewing_submitted_version": False,
                "is_page_edit_locked": False,
                "page_entry_has_open_validation_issues": False,
                "page_entry_has_validation_issue_records": True,
                "form_render_sections": [
                    {
                        "layout_type": "grid",
                        "fields": [
                            {
                                "id": 11,
                                "field_key": "AGE",
                                "label": "Age",
                                "control_type": "number",
                                "value": "999",
                                "display_value": "999",
                                "validation_issue_count": 0,
                                "has_validation_issue_history": True,
                                "validation_issue_histories": [
                                    {
                                        "dataquery_id": "validation_issue_200_snapshot_343",
                                        "status": "ACKNOWLEDGED",
                                        "label": "Validation Issue #200",
                                        "value_snapshot": "999",
                                        "opened_at": "07/31/2026 08:37",
                                        "closed_at": "07/31/2026 08:37",
                                        "messages": [
                                            {
                                                "text": "Ok",
                                                "status": "ACKNOWLEDGED",
                                                "opened_by": "Data Entry",
                                                "opened_at": "07/31/2026 08:37",
                                            }
                                        ],
                                    }
                                ],
                            }
                        ],
                    }
                ],
            },
        )

        self.assertIn('title="Validation Issue History"', rendered)
        self.assertIn("data-validation-issue-modal", rendered)
        self.assertIn('data-history-status="ACKNOWLEDGED"', rendered)
        self.assertIn('data-message-text="Ok"', rendered)
        self.assertNotIn("data-validation-issue-modal-comment", rendered)
        self.assertNotIn("data-validation-issue-modal-submit", rendered)
