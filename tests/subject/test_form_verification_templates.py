from types import SimpleNamespace

from django.template.loader import render_to_string
from django.test import SimpleTestCase


class FormVerificationTemplateTests(SimpleTestCase):
    def _render_subject_detail_verification_screen(self, **overrides) -> str:
        context = {
            "focused_forms": [{"id": 6, "title": "Vitals", "focus_url": "/subjects/1/?mode=verification&event=1&form=6"}],
            "event_navigation": [],
            "focused_event": {"id": 1},
            "focused_form": {"id": 6, "title": "Vitals"},
            "is_form_verification_mode": True,
            "is_subject_detail_viewonly_mode": False,
            "form_verification_review": SimpleNamespace(
                header={
                    "event_name": "Visit 1",
                    "event_start_date": "05/18/2026",
                    "form_name": "Vitals",
                    "form_status": "submitted",
                    "form_version": "1",
                    "last_modified": "05/18/2026",
                },
                rows=[],
            ),
            "form_verification_verify_checked_url": "",
            "form_verification_reopen_url": "",
            "form_verification_certify_page_url": "",
            "form_verification_finalize_page_data_url": "",
            "form_verification_lock_page_url": "",
            "form_verification_lock_blocked_by_queries": False,
            "form_verification_open_query_url": "",
            "form_verification_query_thread_url": "",
            "form_verification_fields_locked": False,
            "form_verification_query_actions_locked": False,
            "form_verification_show_actions_column": True,
            "form_verification_show_field_checkboxes": True,
            "form_verification_show_actions": True,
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
        }
        context.update(overrides)
        return render_to_string("subject/subject_detail.html", context)

    def _render_field_review_table(
        self,
        *,
        show_checkboxes: bool,
        fields_locked: bool = False,
        show_actions: bool = True,
        active_query_id: int | None = 101,
        query_thread_badge_count: int = 2,
        is_checked: bool = False,
        has_verified_query: bool = False,
        open_query_count: int = 0,
        validation_issue_count: int = 0,
        validation_issues: list[dict] | None = None,
        validation_issue_histories: list[dict] | None = None,
        closed_query_histories: list[dict] | None = None,
        active_query_is_answered: bool = False,
        active_query_can_respond: bool = True,
        query_actions_locked: bool = False,
        show_actions_column: bool = True,
        show_all_rows_by_default: bool = False,
        display_order: int = 2,
    ) -> str:
        return render_to_string(
            "subject/includes/form_verification_field_review_table.html",
            {
                "LANGUAGE_CODE": "en",
                "form_verification_fields_locked": fields_locked,
                "form_verification_query_actions_locked": query_actions_locked,
                "form_verification_show_actions_column": show_actions_column,
                "form_verification_show_field_checkboxes": show_checkboxes,
                "form_verification_show_all_rows_by_default": show_all_rows_by_default,
                "form_verification_show_actions": show_actions,
                "form_verification_review": SimpleNamespace(
                    rows=[
                        {
                            "field_template_id": 11,
                            "field_key": "field_11",
                            "display_order": display_order,
                            "is_checked": is_checked,
                            "brief_description": "Field 1",
                            "display_value": "Value 1",
                            "open_query_count": open_query_count,
                            "validation_issue_count": validation_issue_count,
                            "validation_issues": validation_issues or [],
                            "validation_issue_histories": validation_issue_histories or [],
                            "active_query_id": active_query_id,
                            "active_query_is_answered": active_query_is_answered,
                            "active_query_can_respond": active_query_can_respond,
                            "has_verified_query": has_verified_query,
                            "closed_query_histories": closed_query_histories or [],
                            "query_thread_badge_count": query_thread_badge_count,
                            "query_messages": [
                                {
                                    "dataquery_id": 101,
                                    "text": "Newest query",
                                    "status": "open",
                                    "opened_by": "Reviewer",
                                    "opened_at": "05/18/2026 10:00",
                                },
                            ],
                            "modified_by": "User 1",
                        }
                    ],
                ),
            },
        )

    def test_field_review_table_disables_checkboxes_when_status_is_not_reviewable_ui_state(self):
        rendered = self._render_field_review_table(show_checkboxes=False)

        self.assertIn('name="verify_field"', rendered)
        self.assertIn('tabindex="40"', rendered)
        self.assertIn("subject-form-verification-review__col-check", rendered)
        self.assertIn("disabled", rendered)
        self.assertIn('aria-disabled="true"', rendered)

    def test_verification_footer_labels_verify_finalize_and_lock_actions(self):
        rendered = self._render_subject_detail_verification_screen(
            form_verification_verify_checked_url="/api/verify-checked/",
            form_verification_finalize_page_data_url="/api/finalize-page-data/",
            form_verification_lock_page_url="/api/lock-page/",
        )

        self.assertIn("Verify Page", rendered)
        self.assertIn("Finalize Page Data", rendered)
        self.assertIn("Lock Page", rendered)
        self.assertIn("data-form-verification-verify-all", rendered)
        self.assertIn('data-form-verification-page-action="finalize"', rendered)
        self.assertIn('data-form-verification-page-action="lock"', rendered)
        self.assertIn("subject_form_verification_page_actions.js", rendered)

    def test_verification_footer_disables_lock_when_queries_are_not_closed(self):
        rendered = self._render_subject_detail_verification_screen(
            form_verification_lock_blocked_by_queries=True,
        )

        self.assertIn("Lock Page", rendered)
        self.assertIn("Close all queries before locking the form.", rendered)
        self.assertIn("disabled", rendered)
        self.assertNotIn('data-form-verification-page-action="lock"', rendered)
        self.assertNotIn('data-post-url="/api/lock-page/"', rendered)

    def test_verification_screen_renders_event_attestation_panel(self):
        rendered = self._render_subject_detail_verification_screen(
            event_attestation_panel={
                "has_policies": True,
                "summary": {
                    "submitted_page_count": 1,
                    "page_count": 1,
                    "blocking_query_count": 0,
                    "validation_issue_count": 0,
                },
                "policies": [
                    {
                        "policy_id": 51,
                        "code": "VISIT_REVIEW",
                        "action_kind": "REVIEW_COMPLETION",
                        "dialog_title": "Complete Visit Review",
                        "action_label": "Complete Review",
                        "statement_text": "I reviewed this visit.",
                        "confirmation_label": "I confirm.",
                        "success_message": "Review completed.",
                        "requires_confirmation_checkbox": True,
                        "active_attestation": None,
                        "readiness": {"can_submit": True, "blockers": [], "warnings": []},
                        "submit_url": "/api/attest/",
                        "revoke_url": "",
                    }
                ],
                "history": [],
            }
        )

        self.assertIn("Review and Certification", rendered)
        self.assertIn("Complete Review", rendered)
        self.assertIn("I reviewed this visit.", rendered)
        self.assertIn("data-event-attestation-submit", rendered)
        self.assertIn("subject_event_attestation.js", rendered)

    def test_non_verification_screen_hides_event_attestation_panel(self):
        rendered = self._render_subject_detail_verification_screen(
            is_form_verification_mode=False,
            event_attestation_panel={
                "has_policies": True,
                "policies": [],
                "history": [],
            },
        )

        self.assertNotIn("Review and Certification", rendered)
        self.assertNotIn("subject_event_attestation.js", rendered)

    def test_certified_visit_shows_status_and_history_without_certification_form(self):
        rendered = self._render_subject_detail_verification_screen(
            event_attestation_panel={
                "has_policies": True,
                "event_name": "Screening Visit",
                "visit_is_certified": True,
                "current_certification": {
                    "status": "ACTIVE",
                    "signer_name": "Data Assurance User",
                    "attested_at": "2026-08-10T10:00:00+07:00",
                    "scope_digest": "certified-scope-digest",
                    "is_current_scope": True,
                },
                "summary": {
                    "submitted_page_count": 1,
                    "page_count": 1,
                    "blocking_query_count": 0,
                    "validation_issue_count": 0,
                },
                "policies": [
                    {
                        "policy_id": 51,
                        "code": "SCREENING_CERT",
                        "action_kind": "CERTIFICATION",
                        "dialog_title": "Certify Screening Data",
                        "action_label": "Certify Visit",
                        "statement_text": (
                            "I certify that the data entered in this eCRF are complete, "
                            "accurate, and supported by the source documents."
                        ),
                        "confirmation_label": "I confirm.",
                        "requires_confirmation_checkbox": True,
                        "active_attestation": {"status": "ACTIVE", "is_current_scope": True},
                        "readiness": {"can_submit": False, "blockers": [], "warnings": []},
                        "submit_url": "/api/attest/",
                        "revoke_url": "/api/revoke/",
                    }
                ],
                "history": [
                    {
                        "action_label": "Certification completed",
                        "status": "ACTIVE",
                        "signer_name": "Data Assurance User",
                        "attested_at": "2026-08-10T10:00:00+07:00",
                    }
                ],
            }
        )

        self.assertIn("Review and Certification", rendered)
        self.assertIn("Certified", rendered)
        self.assertIn("Data Assurance User", rendered)
        self.assertIn("Attestation history", rendered)
        self.assertIn("Certification completed", rendered)
        self.assertRegex(rendered, r'class="subject-event-attestation__history"\s+open')
        self.assertNotIn("Certify Screening Data", rendered)
        self.assertNotIn("I certify that the data entered", rendered)
        self.assertNotIn("data-event-attestation-policy", rendered)
        self.assertNotIn("data-event-attestation-submit", rendered)
        self.assertNotIn("data-event-attestation-revoke", rendered)
        self.assertNotIn("subject_event_attestation.js", rendered)

    def test_history_is_visible_in_both_read_modes_without_attestation_permissions(self):
        for mode in ("verification", "viewonly"):
            for status in ("ACTIVE", "REVOKED", "INVALIDATED", "SUPERSEDED"):
                with self.subTest(mode=mode, status=status):
                    rendered = self._render_subject_detail_verification_screen(
                        is_form_verification_mode=mode == "verification",
                        is_subject_detail_viewonly_mode=mode == "viewonly",
                        event_attestation_panel={
                            "has_policies": False,
                            "visit_is_certified": False,
                            "policies": [],
                            "history": [
                                {
                                    "action_label": "Certify",
                                    "status": status,
                                    "signer_name": "Data Assurance User",
                                    "attested_at": "2026-08-10T10:00:00+07:00",
                                }
                            ],
                        },
                    )

                    self.assertIn("Attestation history", rendered)
                    self.assertIn(status, rendered)
                    self.assertIn("Data Assurance User", rendered)
                    self.assertIn("2026-08-10T10:00:00+07:00", rendered)
                    self.assertRegex(rendered, r'class="subject-event-attestation__history"\s+open')
                    self.assertNotIn("data-event-attestation-policy", rendered)
                    self.assertNotIn("data-event-attestation-submit", rendered)
                    self.assertNotIn("data-event-attestation-revoke", rendered)
                    self.assertNotIn("subject_event_attestation.js", rendered)

    def test_viewonly_screen_hides_attestation_actions_even_for_authorized_signer(self):
        rendered = self._render_subject_detail_verification_screen(
            is_form_verification_mode=False,
            is_subject_detail_viewonly_mode=True,
            event_attestation_panel={
                "has_policies": True,
                "visit_is_certified": False,
                "policies": [
                    {
                        "dialog_title": "Certify Visit",
                        "action_label": "Certify",
                        "readiness": {"permission_allowed": True, "can_submit": True},
                        "submit_url": "/api/attest/",
                        "revoke_url": "/api/revoke/",
                    }
                ],
                "history": [{"action_label": "Certify", "status": "REVOKED"}],
            },
        )

        self.assertIn("Attestation history", rendered)
        self.assertNotIn("data-event-attestation-submit", rendered)
        self.assertNotIn("data-event-attestation-revoke", rendered)
        self.assertNotIn("subject_event_attestation.js", rendered)

    def test_viewonly_screen_shows_current_certification_and_history(self):
        certification = {
            "action_label": "Certify",
            "status": "ACTIVE",
            "signer_name": "Data Assurance User",
            "attested_at": "2026-08-10T10:00:00+07:00",
            "scope_digest": "certified-scope-digest",
        }
        rendered = self._render_subject_detail_verification_screen(
            is_form_verification_mode=False,
            is_subject_detail_viewonly_mode=True,
            event_attestation_panel={
                "has_policies": False,
                "visit_is_certified": True,
                "current_certification": certification,
                "policies": [],
                "history": [certification],
            },
        )

        self.assertIn("data-event-attestation-certified-status", rendered)
        self.assertIn("Data Assurance User", rendered)
        self.assertIn("Attestation history", rendered)
        self.assertNotIn("data-event-attestation-submit", rendered)
        self.assertNotIn("data-event-attestation-revoke", rendered)

    def test_verification_renders_audit_history_for_each_field_even_when_review_is_locked(self):
        audit_url = "/api/studies/3/subjects/27/events/369/forms/40/audit-history/?form=628"
        rows = [
            {
                "field_template_id": 50,
                "field_key": field_key,
                "brief_description": "Medication",
                "display_value": "Paracetamol",
            }
            for field_key in ("MED_NAME", "MED_NAME__repeat_2")
        ]
        for show_actions in (True, False):
            with self.subTest(show_actions=show_actions):
                rendered = self._render_subject_detail_verification_screen(
                    field_audit_history_url=audit_url,
                    form_verification_review=SimpleNamespace(header={}, rows=rows),
                    form_verification_fields_locked=True,
                    form_verification_query_actions_locked=True,
                    form_verification_show_field_checkboxes=False,
                    form_verification_show_actions_column=show_actions,
                )

                self.assertEqual(rendered.count("data-field-audit-history-modal-trigger"), 2)
                self.assertEqual(rendered.count("data-field-audit-history-modal>"), 1)
                self.assertIn(f'data-audit-history-url="{audit_url}"', rendered)
                self.assertIn('data-field-template-id="50"', rendered)
                self.assertIn('data-field-key="MED_NAME"', rendered)
                self.assertIn('data-field-key="MED_NAME__repeat_2"', rendered)
                self.assertIn("images/datacapture/history.svg", rendered)
                self.assertIn("subject_field_audit_history_modal.js", rendered)
                audit_button = self._action_button_markup(rendered, "data-field-audit-history-modal-trigger")
                self.assertIn('aria-label="Audit History"', audit_button)
                self.assertNotIn("disabled", audit_button)
                self.assertNotIn("hidden", audit_button)
                self.assertNotIn("data-datacapture-reason-modal", rendered)

    def test_data_entry_keeps_shared_field_audit_history_modal(self):
        rendered = self._render_subject_detail_verification_screen(
            is_form_verification_mode=False,
            field_audit_history_url="/api/field-audit-history/?form=628",
        )

        self.assertEqual(rendered.count("data-field-audit-history-modal>"), 1)
        self.assertIn("subject_field_audit_history_modal.js", rendered)
        self.assertIn("data-datacapture-reason-modal", rendered)
        for column in ("Audit Event", "Changed At", "Changed By", "Field Name", "Value From", "Value To"):
            self.assertIn(column, rendered)

    def test_field_audit_history_controls_are_absent_without_endpoint(self):
        rendered_table = self._render_field_review_table(show_checkboxes=True)
        rendered_screen = self._render_subject_detail_verification_screen()

        self.assertNotIn("data-field-audit-history-modal-trigger", rendered_table)
        self.assertNotIn("data-field-audit-history-modal>", rendered_screen)

    def test_verification_screen_loads_readonly_validation_issue_modal(self):
        rendered = self._render_subject_detail_verification_screen()

        self.assertIn("data-validation-issue-modal", rendered)
        self.assertIn("subject_validation_issue_modal.js", rendered)
        self.assertNotIn("data-validation-issue-modal-submit", rendered)

    def test_field_review_table_highlights_validation_issue_and_renders_action(self):
        rendered = self._render_field_review_table(
            show_checkboxes=True,
            validation_issue_count=1,
            validation_issues=[
                {
                    "id": 200,
                    "rule_id": 31,
                    "message": "Age is outside the eligible range.",
                    "failed_value_display": "999",
                    "mode": "soft_warning",
                    "severity": "warning",
                    "status": "OPEN",
                    "created_at": "07/31/2026 08:34",
                }
            ],
            validation_issue_histories=[
                {
                    "dataquery_id": "validation_issue_200_snapshot_341",
                    "status": "FAIL",
                    "label": "Validation Issue #200",
                    "value_snapshot": "999",
                    "opened_at": "07/31/2026 08:34",
                    "closed_at": "",
                    "messages": [
                        {
                            "dataquery_id": "validation_issue_200_snapshot_341",
                            "text": "Age is outside the eligible range.",
                            "status": "FAIL",
                            "tone": "warning",
                            "opened_by": "",
                            "opened_at": "07/31/2026 08:34",
                        }
                    ],
                }
            ],
        )

        self.assertIn("subject-form-verification-review__row--has-validation-issue", rendered)
        self.assertIn('data-has-validation-issue="true"', rendered)
        self.assertIn("data-validation-issue-modal-trigger", rendered)
        self.assertIn("images/datacapture/warning.svg", rendered)
        self.assertIn("data-validation-issue-badge", rendered)
        self.assertIn("data-validation-issue-source", rendered)
        self.assertIn('data-issue-message="Age is outside the eligible range."', rendered)
        self.assertIn('data-history-value="999"', rendered)
        self.assertIn('data-message-text="Age is outside the eligible range."', rendered)

    def test_field_review_table_hides_actions_column_without_submitted_entry(self):
        rendered = self._render_field_review_table(
            show_checkboxes=False,
            show_actions=False,
            active_query_id=None,
            query_thread_badge_count=0,
            show_actions_column=False,
        )

        self.assertNotIn(">Actions<", rendered)
        self.assertNotIn("data-query-modal-trigger", rendered)
        self.assertNotIn("data-query-thread-modal-trigger", rendered)

    def test_field_review_action_button_is_enabled_when_page_status_is_not_locked(self):
        rendered = self._render_field_review_table(
            show_checkboxes=True,
            fields_locked=False,
            active_query_id=None,
            query_thread_badge_count=0,
        )

        action_button = self._action_button_markup(rendered, "data-query-modal-trigger")

        self.assertIn("subject-form-verification-review__action-btn", action_button)
        self.assertNotIn("hidden", action_button)
        self.assertNotIn("disabled", action_button)
        self.assertNotIn('aria-disabled="true"', action_button)
        self.assertIn("data-query-modal-trigger", action_button)
        self.assertIn('data-field-template-id="11"', action_button)
        self.assertIn('data-field-label="Field 1"', action_button)
        self.assertIn('data-field-key="field_11"', action_button)
        self.assertIn('data-field-value="Value 1"', action_button)

    def test_field_review_action_button_is_hidden_when_field_has_open_query(self):
        rendered = self._render_field_review_table(show_checkboxes=True, fields_locked=False)

        action_button = self._action_button_markup(rendered, "data-query-modal-trigger")

        self.assertIn("hidden", action_button)

    def test_field_review_action_button_stays_visible_when_field_is_verified(self):
        rendered = self._render_field_review_table(
            show_checkboxes=True,
            fields_locked=False,
            active_query_id=None,
            query_thread_badge_count=0,
            is_checked=True,
        )

        action_button = self._action_button_markup(rendered, "data-query-modal-trigger")

        self.assertNotIn("hidden", action_button)

    def test_field_review_table_hides_verified_rows_by_default_filter(self):
        rendered = self._render_field_review_table(
            show_checkboxes=True,
            fields_locked=False,
            active_query_id=None,
            query_thread_badge_count=0,
            is_checked=True,
        )

        row_start = rendered.index('data-field-template-id="11"')
        tr_start = rendered.rfind("<tr", 0, row_start)
        tr_end = rendered.index(">", row_start)
        row = rendered[tr_start : tr_end + 1]

        self.assertIn('data-field-verified="true"', row)
        self.assertIn("hidden", row)

    def test_field_review_table_shows_verified_rows_when_show_all_is_default(self):
        rendered = self._render_field_review_table(
            show_checkboxes=True,
            fields_locked=True,
            active_query_id=None,
            query_thread_badge_count=0,
            is_checked=True,
            show_all_rows_by_default=True,
            closed_query_histories=[
                {
                    "dataquery_id": 201,
                    "label": "Query #201",
                    "opened_at": "05/18/2026 09:00",
                    "closed_at": "05/18/2026 10:00",
                    "messages": [],
                },
            ],
        )

        row_start = rendered.index('data-field-template-id="11"')
        tr_start = rendered.rfind("<tr", 0, row_start)
        tr_end = rendered.index(">", row_start)
        row = rendered[tr_start : tr_end + 1]
        history_button = self._action_button_markup(rendered, "data-query-history-modal-trigger")

        self.assertIn('data-field-verified="true"', row)
        self.assertNotIn("hidden", row)
        self.assertNotIn("hidden", history_button)

    def test_field_review_checkbox_stays_enabled_when_verified_field_is_reviewable(self):
        rendered = self._render_field_review_table(
            show_checkboxes=True,
            fields_locked=False,
            active_query_id=None,
            query_thread_badge_count=0,
            is_checked=True,
        )

        checkbox_start = rendered.index('name="verify_field"')
        input_start = rendered.rfind("<input", 0, checkbox_start)
        input_end = rendered.index(">", checkbox_start)
        checkbox = rendered[input_start : input_end + 1]

        self.assertIn("checked", checkbox)
        self.assertNotIn("disabled", checkbox)
        self.assertNotIn('aria-disabled="true"', checkbox)

    def test_field_review_action_button_stays_visible_when_field_has_query_history(self):
        rendered = self._render_field_review_table(
            show_checkboxes=True,
            fields_locked=False,
            active_query_id=None,
            query_thread_badge_count=0,
            has_verified_query=True,
        )

        action_button = self._action_button_markup(rendered, "data-query-modal-trigger")

        self.assertNotIn("hidden", action_button)

    def test_field_review_checkbox_stays_enabled_when_field_has_open_query(self):
        rendered = self._render_field_review_table(
            show_checkboxes=True,
            fields_locked=False,
            active_query_id=101,
            open_query_count=1,
        )

        checkbox_start = rendered.index('name="verify_field"')
        input_start = rendered.rfind("<input", 0, checkbox_start)
        input_end = rendered.index(">", checkbox_start)
        checkbox = rendered[input_start : input_end + 1]

        self.assertNotIn("disabled", checkbox)
        self.assertNotIn('aria-disabled="true"', checkbox)
        self.assertIn('data-blocked-by-open-query="true"', checkbox)

    def test_field_review_table_shows_validation_issue_count_and_disables_checkbox(self):
        rendered = self._render_field_review_table(
            show_checkboxes=True,
            fields_locked=False,
            active_query_id=None,
            query_thread_badge_count=0,
            validation_issue_count=2,
        )

        checkbox_start = rendered.index('name="verify_field"')
        input_start = rendered.rfind("<input", 0, checkbox_start)
        input_end = rendered.index(">", checkbox_start)
        checkbox = rendered[input_start : input_end + 1]

        self.assertIn(">Validation Issues<", rendered)
        self.assertIn("data-validation-issue-count", rendered)
        self.assertIn(">2</td>", rendered)
        self.assertIn("disabled", checkbox)
        self.assertIn('aria-disabled="true"', checkbox)
        self.assertIn('data-blocked-by-validation-issue="true"', checkbox)

    def test_field_review_action_button_stays_enabled_when_page_status_is_locked(self):
        rendered = self._render_field_review_table(show_checkboxes=True, fields_locked=True)

        action_button = self._action_button_markup(rendered, "data-query-modal-trigger")

        self.assertIn("subject-form-verification-review__action-btn", action_button)
        self.assertNotIn("disabled", action_button)
        self.assertNotIn('aria-disabled="true"', action_button)

    def test_field_review_open_query_is_disabled_but_current_query_stays_clickable_when_query_actions_are_locked(self):
        rendered = self._render_field_review_table(
            show_checkboxes=True,
            fields_locked=False,
            query_actions_locked=True,
            active_query_id=101,
            query_thread_badge_count=1,
        )

        open_query_button = self._action_button_markup(rendered, "data-query-modal-trigger")
        current_query_button = self._action_button_markup(rendered, "data-query-thread-modal-trigger")

        self.assertIn("subject-form-verification-review__action-btn", open_query_button)
        self.assertIn("disabled", open_query_button)
        self.assertIn('aria-disabled="true"', open_query_button)
        self.assertNotIn("disabled", current_query_button)
        self.assertNotIn('aria-disabled="true"', current_query_button)
        self.assertIn('data-query-can-respond="true"', current_query_button)

    def test_field_review_current_query_embeds_readonly_permission_flag(self):
        rendered = self._render_field_review_table(
            show_checkboxes=True,
            active_query_id=101,
            active_query_can_respond=False,
        )

        current_query_button = self._action_button_markup(rendered, "data-query-thread-modal-trigger")

        self.assertNotIn("disabled", current_query_button)
        self.assertIn('data-query-can-respond="false"', current_query_button)

    def test_field_review_table_embeds_latest_query_messages_for_modal(self):
        rendered = self._render_field_review_table(show_checkboxes=True)

        self.assertIn("data-query-message-source", rendered)
        self.assertIn('data-message-dataquery-id="101"', rendered)
        self.assertIn('data-message-text="Newest query"', rendered)
        self.assertIn('data-message-status="open"', rendered)
        self.assertIn('data-message-opened-by="Reviewer"', rendered)

    def test_field_review_table_renders_queries_button_with_badge(self):
        rendered = self._render_field_review_table(show_checkboxes=True)

        queries_button = self._action_button_markup(rendered, "data-query-thread-modal-trigger")

        self.assertIn("data-query-thread-modal-trigger", queries_button)
        self.assertIn('data-active-query-id="101"', queries_button)
        self.assertIn('data-field-template-id="11"', queries_button)
        self.assertIn('title="Current Query"', queries_button)
        self.assertIn('aria-label="Current Query"', queries_button)
        self.assertNotIn("hidden", queries_button)
        self.assertIn("images/datacapture/message.svg", rendered)
        self.assertIn("data-query-thread-badge", rendered)
        self.assertIn(">2</span>", rendered)

    def test_field_review_table_hides_current_query_button_without_open_query(self):
        rendered = self._render_field_review_table(
            show_checkboxes=True,
            active_query_id=None,
            query_thread_badge_count=0,
        )

        queries_button = self._action_button_markup(rendered, "data-query-thread-modal-trigger")

        self.assertIn("hidden", queries_button)
        self.assertIn("disabled", queries_button)
        self.assertIn('aria-disabled="true"', queries_button)
        self.assertNotIn("data-query-thread-badge", rendered)

    def test_field_review_table_marks_current_query_button_when_query_is_answered(self):
        rendered = self._render_field_review_table(
            show_checkboxes=True,
            active_query_id=101,
            active_query_is_answered=True,
        )

        queries_button = self._action_button_markup(rendered, "data-query-thread-modal-trigger")

        self.assertIn('data-query-answered="true"', queries_button)

    def test_field_review_table_shows_queries_history_button_for_closed_queries(self):
        rendered = self._render_field_review_table(
            show_checkboxes=True,
            active_query_id=None,
            query_thread_badge_count=0,
            closed_query_histories=[
                {
                    "dataquery_id": 201,
                    "label": "Query #201",
                    "opened_at": "05/18/2026 09:00",
                    "closed_at": "05/18/2026 10:00",
                    "messages": [
                        {
                            "dataquery_id": 201,
                            "text": "Closed message",
                            "status": "comment",
                            "opened_by": "Reviewer",
                            "opened_at": "05/18/2026 09:30",
                        },
                    ],
                },
            ],
        )

        history_button = self._action_button_markup(rendered, "data-query-history-modal-trigger")

        self.assertIn('title="Queries History"', history_button)
        self.assertIn("images/datacapture/history.svg", rendered)
        self.assertNotIn("hidden", history_button)
        self.assertIn("data-query-history-source", rendered)
        self.assertIn('data-history-dataquery-id="201"', rendered)
        self.assertIn('data-message-text="Closed message"', rendered)

    def test_field_review_table_hides_queries_history_button_without_closed_queries(self):
        rendered = self._render_field_review_table(
            show_checkboxes=True,
            active_query_id=None,
            query_thread_badge_count=0,
        )

        history_button = self._action_button_markup(rendered, "data-query-history-modal-trigger")

        self.assertIn("hidden", history_button)

    def test_field_review_table_renders_repeat_group_item_context(self):
        rendered = render_to_string(
            "subject/includes/form_verification_field_review_table.html",
            {
                "LANGUAGE_CODE": "en",
                "form_verification_fields_locked": False,
                "form_verification_query_actions_locked": False,
                "form_verification_show_actions_column": True,
                "form_verification_show_field_checkboxes": True,
                "form_verification_review": SimpleNamespace(
                    rows=[
                        {
                            "field_template_id": 21,
                            "field_key": "MED_NAME__repeat_2",
                            "repeat_instance_index": 2,
                            "is_repeatable_group_item": True,
                            "section_code": "MEDS",
                            "section_title": "Medication History",
                            "group_item_label": "2",
                            "is_checked": False,
                            "brief_description": "Medication",
                            "display_value": "Paracetamol",
                            "open_query_count": 0,
                            "validation_issue_count": 0,
                            "validation_issues": [],
                            "active_query_id": None,
                            "active_query_is_answered": False,
                            "active_query_can_respond": False,
                            "has_verified_query": False,
                            "closed_query_histories": [],
                            "query_thread_badge_count": 0,
                            "query_messages": [],
                            "modified_by": "User 1",
                        }
                    ],
                ),
            },
        )

        self.assertIn('data-field-key="MED_NAME__repeat_2"', rendered)
        self.assertIn('data-repeat-instance-index="2"', rendered)
        self.assertIn('data-section-code="MEDS"', rendered)
        self.assertIn("Medication History", rendered)
        self.assertIn("Group Item", rendered)

    def test_field_review_panel_renders_open_query_and_thread_query_modals(self):
        rendered = render_to_string(
            "subject/includes/form_verification_field_review.html",
            {
                "LANGUAGE_CODE": "vi",
                "form_verification_fields_locked": False,
                "form_verification_query_actions_locked": False,
                "form_verification_show_actions_column": True,
                "form_verification_show_field_checkboxes": True,
                "form_verification_show_actions": True,
                "form_verification_open_query_url": "/open-query/",
                "form_verification_query_thread_url": "/query-thread/",
                "focused_render_entry": SimpleNamespace(id=101),
                "form_verification_review": SimpleNamespace(
                    header={
                        "event_name": "Visit 1",
                        "event_start_date": "05/18/2026",
                        "form_name": "Vitals",
                        "form_status": "submitted",
                        "form_version": "1",
                        "last_modified": "05/18/2026",
                    },
                    rows=[],
                ),
            },
        )

        self.assertIn('data-review-page-entry-id="101"', rendered)
        self.assertIn('data-review-entry-version="1"', rendered)
        self.assertIn('data-review-page-status="submitted"', rendered)
        self.assertIn("data-open-query-modal", rendered)
        self.assertIn('data-open-query-url="/open-query/"', rendered)
        self.assertIn("data-open-query-modal-comment-input", rendered)
        self.assertIn("data-open-query-modal-submit", rendered)
        self.assertIn("data-open-query-modal-close", rendered)
        self.assertIn("data-verification-item-filter", rendered)
        self.assertIn("Show all items", rendered)
        self.assertIn("Show items needing verification", rendered)
        self.assertIn('value="needs_verification"', rendered)
        self.assertIn("checked", rendered)
        self.assertIn("data-query-modal", rendered)
        self.assertIn('data-query-thread-url="/query-thread/"', rendered)
        self.assertIn("Mở Câu hỏi cho trường", rendered)
        self.assertIn("data-query-modal-comment-input", rendered)
        self.assertIn("data-query-modal-reply", rendered)
        self.assertIn("data-query-modal-request-clarification", rendered)
        self.assertIn("data-query-modal-reply-close", rendered)
        self.assertIn("data-query-modal-close-query", rendered)
        self.assertIn("data-query-modal-reopen", rendered)
        self.assertIn("data-query-modal-cancel-query", rendered)
        self.assertIn("data-query-history-modal-reopen", rendered)
        self.assertIn("Answer", rendered)
        self.assertIn("Request Clarification", rendered)
        self.assertIn("Resolve", rendered)
        self.assertIn("Reopen", rendered)
        self.assertIn("Cancel", rendered)
        self.assertIn("Close", rendered)
        self.assertIn("Dismiss", rendered)
        self.assertIn("data-query-modal-messages", rendered)
        self.assertIn("data-query-history-modal", rendered)
        self.assertIn("data-query-history-modal-list", rendered)
        self.assertIn("data-query-history-modal-messages", rendered)
        self.assertIn("data-query-history-modal-close", rendered)

    def test_field_review_panel_can_default_to_show_all_items(self):
        rendered = render_to_string(
            "subject/includes/form_verification_field_review.html",
            {
                "LANGUAGE_CODE": "en",
                "form_verification_fields_locked": True,
                "form_verification_query_actions_locked": False,
                "form_verification_show_actions_column": True,
                "form_verification_show_field_checkboxes": True,
                "form_verification_show_all_rows_by_default": True,
                "form_verification_open_query_url": "/open-query/",
                "form_verification_query_thread_url": "/query-thread/",
                "focused_render_entry": SimpleNamespace(id=101),
                "form_verification_review": SimpleNamespace(
                    header={
                        "event_name": "Visit 1",
                        "event_start_date": "05/18/2026",
                        "form_name": "Vitals",
                        "form_status": "verified",
                        "form_version": "1",
                        "last_modified": "05/18/2026",
                    },
                    rows=[],
                ),
            },
        )

        show_all_input = self._input_markup(rendered, 'value="all"')
        needs_input = self._input_markup(rendered, 'value="needs_verification"')

        self.assertIn("checked", show_all_input)
        self.assertNotIn("checked", needs_input)

    def test_subject_detail_renders_revert_verification_reason_modal(self):
        rendered = render_to_string(
            "subject/subject_detail.html",
            {
                "focused_forms": [{"id": 6, "title": "Vitals", "focus_url": "/subjects/1/?mode=verification&event=1&form=6"}],
                "event_navigation": [],
                "focused_event": {"id": 1},
                "focused_form": {"id": 6, "title": "Vitals"},
                "is_form_verification_mode": True,
                "is_subject_detail_viewonly_mode": False,
                "form_verification_review": SimpleNamespace(
                    header={
                        "event_name": "Visit 1",
                        "event_start_date": "05/18/2026",
                        "form_name": "Vitals",
                        "form_status": "submitted",
                        "form_version": "1",
                        "last_modified": "05/18/2026",
                    },
                    rows=[],
                ),
                "form_verification_verify_checked_url": "/api/verify-checked/",
                "form_verification_reopen_url": "",
                "form_verification_open_query_url": "",
                "form_verification_query_thread_url": "",
                "form_verification_fields_locked": False,
                "form_verification_query_actions_locked": False,
                "form_verification_show_actions_column": True,
                "form_verification_show_field_checkboxes": True,
                "form_verification_show_actions": True,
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

        self.assertIn("Reason for Revert Verification", rendered)
        self.assertIn("data-form-verification-revert-reason-modal", rendered)
        self.assertIn("data-form-verification-revert-reason-fields", rendered)
        self.assertIn("Date of Verify", rendered)
        self.assertIn("Field", rendered)
        self.assertIn("Reason", rendered)

    @staticmethod
    def _action_button_markup(rendered: str, marker: str) -> str:
        class_index = rendered.index(marker)
        button_start = rendered.rfind("<button", 0, class_index)
        button_end = rendered.index(">", class_index)
        return rendered[button_start : button_end + 1]

    @staticmethod
    def _input_markup(rendered: str, marker: str) -> str:
        marker_index = rendered.index(marker)
        input_start = rendered.rfind("<input", 0, marker_index)
        input_end = rendered.index(">", marker_index)
        return rendered[input_start : input_end + 1]

    def test_field_review_table_shows_checkbox_column_when_status_can_show_review_controls(self):
        rendered = self._render_field_review_table(show_checkboxes=True)

        self.assertIn('name="verify_field"', rendered)
        self.assertIn("subject-form-verification-review__col-check", rendered)
