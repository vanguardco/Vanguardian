from contextlib import nullcontext
from datetime import datetime, timezone
from types import SimpleNamespace
from unittest.mock import patch

from django.template.loader import render_to_string
from django.test import RequestFactory, SimpleTestCase
from django.urls import reverse
from django.utils import translation

from apps.core.choices import EventInstanceStatusChoices
from apps.datacapture.domain import DataCapturePageState
from apps.subject.application.services.add_repeating_event_instance import (
    AddRepeatingSubjectEventInstanceService,
    CurrentRepeatingEventOpenError,
    MaxRepeatingEventInstancesExceededError,
)
from apps.subject.infrastructure.repositories.repeating_event_instance import (
    CreatedRepeatingEventInstanceSnapshot,
    DjangoSubjectRepeatingEventInstanceRepository,
    RepeatingEventDefinitionSnapshot,
    SubjectEventInstanceSummary,
    SubjectSnapshot,
)
from apps.subject.presentation.web.views.detail_navigation import SubjectDetailNavigationMixin
from apps.subject.presentation.web.views.repeating_event_instance import (
    SubjectAddRepeatingEventInstanceView,
)


class AddRepeatingSubjectEventInstanceServiceTests(SimpleTestCase):
    def test_creates_next_repeat_with_open_status(self):
        now = datetime(2026, 5, 18, 9, 30, tzinfo=timezone.utc)
        repository = _RepeatingEventRepositoryStub(
            now=now,
            event_instances=[
                SubjectEventInstanceSummary(id=1, status=EventInstanceStatusChoices.COMPLETED, repeat_index=1),
                SubjectEventInstanceSummary(id=2, status=EventInstanceStatusChoices.VERIFIED, repeat_index=2),
            ],
            max_repeats=3,
        )

        with patch(
            "apps.subject.application.services.add_repeating_event_instance.transaction.atomic",
            return_value=nullcontext(),
        ):
            created_event = AddRepeatingSubjectEventInstanceService(
                repository=repository
            ).execute(
                study_id=1,
                subject_id=20,
                event_definition_id=100,
                actor_user_id=99,
            )

        self.assertEqual(created_event.repeat_index, 3)
        self.assertEqual(created_event.status, EventInstanceStatusChoices.OPEN)
        self.assertEqual(repository.created_kwargs["repeat_index"], 3)
        self.assertEqual(repository.created_kwargs["now"], now)
        self.assertEqual(repository.created_kwargs["actor_user_id"], 99)


class SubjectDetailNavigationMixinTests(SimpleTestCase):
    def test_build_event_navigation_hides_inactive_branch_events(self):
        subject = SimpleNamespace(pk=3, study_id=1)

        def event_instance(*, pk, code, status, sequence_no):
            event_definition = SimpleNamespace(
                id=pk,
                pk=pk,
                code=code,
                name=code,
                sequence_no=sequence_no,
                is_repeating=False,
                max_repeats=None,
            )
            return SimpleNamespace(
                pk=pk,
                event_definition_id=pk,
                event_definition=event_definition,
                event_name_snapshot=code,
                event_code_snapshot=code,
                status=status,
                repeat_index=1,
                completed_at=None,
            )

        visible_follow_up = event_instance(
            pk=10,
            code="FU",
            status=EventInstanceStatusChoices.OPEN,
            sequence_no=10,
        )
        events = [
            visible_follow_up,
            event_instance(
                pk=11,
                code="ET",
                status=EventInstanceStatusChoices.NOT_READY,
                sequence_no=20,
            ),
            event_instance(
                pk=12,
                code="CANCELLED_FU",
                status=EventInstanceStatusChoices.CANCELLED,
                sequence_no=30,
            ),
            event_instance(
                pk=13,
                code="SKIPPED_FU",
                status=EventInstanceStatusChoices.SKIPPED,
                sequence_no=40,
            ),
        ]

        class _View(SubjectDetailNavigationMixin):
            def __init__(self, subject_obj):
                self.object = subject_obj

        with (
            patch(
                "apps.subject.presentation.web.views.detail_navigation.SubjectEventInstance.objects.filter",
                side_effect=[
                    _FakeQuerySet(events),
                    _FakeQuerySet(
                        [
                            SimpleNamespace(
                                id=visible_follow_up.pk,
                                event_definition_id=visible_follow_up.event_definition_id,
                                status=visible_follow_up.status,
                            )
                        ]
                    ),
                ],
            ),
            patch(
                "apps.subject.presentation.web.views.detail_navigation.EventFormBinding.objects.filter",
                return_value=_FakeQuerySet([]),
            ),
            patch(
                "apps.subject.presentation.web.views.detail_navigation.list_form_instances_for_event_instances",
                return_value={},
            ),
        ):
            payload = _View(subject)._build_event_navigation()

        self.assertEqual([item["code"] for item in payload], ["FU"])

    def test_cancelled_event_keeps_only_forms_with_submitted_data(self):
        subject = SimpleNamespace(pk=3, study_id=1)
        event_definition = SimpleNamespace(
            id=76,
            pk=76,
            code="VISIT_1",
            name="Visit 1",
            sequence_no=1,
            is_repeating=False,
            max_repeats=None,
        )
        event_instance = SimpleNamespace(
            pk=76,
            event_definition_id=76,
            event_definition=event_definition,
            event_name_snapshot="Visit 1",
            event_code_snapshot="VISIT_1",
            status=EventInstanceStatusChoices.CANCELLED,
            repeat_index=1,
            completed_at=None,
        )
        bindings = [
            SimpleNamespace(
                pk=401,
                event_definition_id=76,
                form_definition=SimpleNamespace(pk=15, code="COMPLETED_CRF"),
            ),
            SimpleNamespace(
                pk=402,
                event_definition_id=76,
                form_definition=SimpleNamespace(pk=16, code="DRAFT_CRF"),
            ),
        ]
        form_instances = [
            SimpleNamespace(
                event_form_binding_id=401,
                display_label="Completed CRF",
                page_state_id=501,
                status=DataCapturePageState.SUBMITTED,
            ),
            SimpleNamespace(
                event_form_binding_id=402,
                display_label="Draft CRF",
                page_state_id=502,
                status=DataCapturePageState.IN_PROGRESS,
            ),
        ]

        class _View(SubjectDetailNavigationMixin):
            def __init__(self, subject_obj):
                self.object = subject_obj

        with (
            patch(
                "apps.subject.presentation.web.views.detail_navigation.SubjectEventInstance.objects.filter",
                side_effect=[
                    _FakeQuerySet([event_instance]),
                    _FakeQuerySet(
                        [
                            SimpleNamespace(
                                id=76,
                                event_definition_id=76,
                                status=EventInstanceStatusChoices.CANCELLED,
                            )
                        ]
                    ),
                ],
            ),
            patch(
                "apps.subject.presentation.web.views.detail_navigation.EventFormBinding.objects.filter",
                return_value=_FakeQuerySet(bindings),
            ),
            patch(
                "apps.subject.presentation.web.views.detail_navigation.list_form_instances_for_event_instance",
                return_value=form_instances,
            ),
            patch(
                "apps.subject.presentation.web.views.detail_navigation.CrfTemplateQueryService._translated_value",
                side_effect=["Completed CRF", "Draft CRF"],
            ),
            patch(
                "apps.subject.presentation.web.views.detail_navigation.list_page_state_ids_with_open_reconcile_workbench_items",
                return_value=set(),
            ),
        ):
            payload = _View(subject)._build_event_navigation()

        self.assertEqual([item["code"] for item in payload], ["VISIT_1"])
        self.assertEqual(
            [form["code"] for form in payload[0]["forms"]],
            ["COMPLETED_CRF"],
        )

    def test_build_event_navigation_prefers_form_instance_display_label(self):
        subject = SimpleNamespace(pk=3, study_id=1)
        event_definition = SimpleNamespace(
            id=76,
            pk=76,
            code="SCREENING",
            name="Screening",
            sequence_no=1,
            is_repeating=False,
            max_repeats=None,
        )
        event_instance = SimpleNamespace(
            pk=76,
            event_definition_id=76,
            event_definition=event_definition,
            event_name_snapshot="Screening",
            event_code_snapshot="SCREENING",
            status=EventInstanceStatusChoices.OPEN,
            repeat_index=1,
            completed_at=None,
        )
        binding = SimpleNamespace(
            pk=401,
            event_definition_id=76,
            form_definition=SimpleNamespace(pk=15, code="AE"),
        )
        form_instance = SimpleNamespace(
            event_form_binding_id=401,
            display_label="AE #1 — acxc",
        )

        class _View(SubjectDetailNavigationMixin):
            def __init__(self, subject_obj):
                self.object = subject_obj

        with (
            patch(
                "apps.subject.presentation.web.views.detail_navigation.SubjectEventInstance.objects.filter",
                side_effect=[
                    _FakeQuerySet([event_instance]),
                    _FakeQuerySet([SimpleNamespace(id=76, event_definition_id=76, status=EventInstanceStatusChoices.OPEN)]),
                ],
            ),
            patch(
                "apps.subject.presentation.web.views.detail_navigation.EventFormBinding.objects.filter",
                return_value=_FakeQuerySet([binding]),
            ),
            patch(
                "apps.subject.presentation.web.views.detail_navigation.list_form_instances_for_event_instance",
                return_value=[form_instance],
            ),
            patch(
                "apps.subject.presentation.web.views.detail_navigation.CrfTemplateQueryService._translated_value",
                return_value="Adverse Event Log",
            ),
        ):
            payload = _View(subject)._build_event_navigation()

        self.assertEqual(payload[0]["forms"][0]["title"], "AE #1 — acxc")

    def test_default_focus_prefers_oldest_open_event(self):
        navigation = [
            {"id": "1", "status": EventInstanceStatusChoices.COMPLETED},
            {"id": "2", "status": EventInstanceStatusChoices.OPEN},
            {"id": "3", "status": EventInstanceStatusChoices.OPEN},
        ]

        focused_event = SubjectDetailNavigationMixin._resolve_default_focus_event(navigation)

        self.assertEqual(focused_event["id"], "2")

    def test_form_sidebar_tone_marks_open_reconcile_as_danger_before_submitted_success(self):
        subject = SimpleNamespace(pk=3, study_id=1)
        event_definition = SimpleNamespace(
            id=76,
            pk=76,
            code="SCREENING",
            name="Screening",
            sequence_no=1,
            is_repeating=False,
            max_repeats=None,
        )
        event_instance = SimpleNamespace(
            pk=76,
            event_definition_id=76,
            event_definition=event_definition,
            event_name_snapshot="Screening",
            event_code_snapshot="SCREENING",
            status=EventInstanceStatusChoices.OPEN,
            repeat_index=1,
            completed_at=None,
        )
        adverse_event_binding = SimpleNamespace(
            pk=401,
            event_definition_id=76,
            form_definition=SimpleNamespace(pk=15, code="AE"),
        )
        vitals_binding = SimpleNamespace(
            pk=402,
            event_definition_id=76,
            form_definition=SimpleNamespace(pk=16, code="VS"),
        )
        adverse_event_instance = SimpleNamespace(
            page_state_id=10,
            event_form_binding_id=401,
            display_label="AE #1",
            status="submitted",
        )
        vitals_instance = SimpleNamespace(
            page_state_id=20,
            event_form_binding_id=402,
            display_label="Vitals",
            status="submitted",
        )

        class _View(SubjectDetailNavigationMixin):
            def __init__(self, subject_obj):
                self.object = subject_obj

        with (
            patch(
                "apps.subject.presentation.web.views.detail_navigation.SubjectEventInstance.objects.filter",
                side_effect=[
                    _FakeQuerySet([event_instance]),
                    _FakeQuerySet([SimpleNamespace(id=76, event_definition_id=76, status=EventInstanceStatusChoices.OPEN)]),
                ],
            ),
            patch(
                "apps.subject.presentation.web.views.detail_navigation.EventFormBinding.objects.filter",
                return_value=_FakeQuerySet([adverse_event_binding, vitals_binding]),
            ),
            patch(
                "apps.subject.presentation.web.views.detail_navigation.list_form_instances_for_event_instance",
                return_value=[adverse_event_instance, vitals_instance],
            ),
            patch(
                "apps.subject.presentation.web.views.detail_navigation.CrfTemplateQueryService._translated_value",
                side_effect=["Adverse Event Log", "Vitals"],
            ),
            patch(
                "apps.subject.presentation.web.views.detail_navigation.list_page_state_ids_with_open_reconcile_workbench_items",
                return_value={10},
            ),
        ):
            payload = _View(subject)._build_event_navigation()

        self.assertEqual(payload[0]["forms"][0]["sidebar_tone"], "danger")
        self.assertEqual(payload[0]["forms"][1]["sidebar_tone"], "success")


class _FakeQuerySet(list):
    def exclude(self, **kwargs):
        if "status__in" in kwargs:
            excluded_statuses = set(kwargs["status__in"])
            return _FakeQuerySet(
                [item for item in self if getattr(item, "status", None) not in excluded_statuses]
            )
        if "status" in kwargs:
            excluded_status = kwargs["status"]
            return _FakeQuerySet(
                [item for item in self if getattr(item, "status", None) != excluded_status]
            )
        return self

    def select_related(self, *args, **kwargs):
        return self

    def prefetch_related(self, *args, **kwargs):
        return self

    def order_by(self, *args, **kwargs):
        return self

    def only(self, *args, **kwargs):
        return self

    def test_blocks_when_open_instance_exists(self):
        repository = _RepeatingEventRepositoryStub(
            event_instances=[
                SubjectEventInstanceSummary(id=1, status=EventInstanceStatusChoices.OPEN, repeat_index=1),
            ],
        )

        with (
            patch(
                "apps.subject.application.services.add_repeating_event_instance.transaction.atomic",
                return_value=nullcontext(),
            ),
            self.assertRaises(CurrentRepeatingEventOpenError),
        ):
            AddRepeatingSubjectEventInstanceService(repository=repository).execute(
                study_id=1,
                subject_id=20,
                event_definition_id=100,
                actor_user_id=99,
            )

        self.assertIsNone(repository.created_kwargs)

    def test_blocks_when_count_reaches_max_repeats(self):
        repository = _RepeatingEventRepositoryStub(
            event_instances=[
                SubjectEventInstanceSummary(id=1, status=EventInstanceStatusChoices.VERIFIED, repeat_index=1),
                SubjectEventInstanceSummary(id=2, status=EventInstanceStatusChoices.COMPLETED, repeat_index=2),
            ],
            max_repeats=2,
        )

        with (
            patch(
                "apps.subject.application.services.add_repeating_event_instance.transaction.atomic",
                return_value=nullcontext(),
            ),
            self.assertRaises(MaxRepeatingEventInstancesExceededError),
        ):
            AddRepeatingSubjectEventInstanceService(repository=repository).execute(
                study_id=1,
                subject_id=20,
                event_definition_id=100,
                actor_user_id=99,
            )

        self.assertIsNone(repository.created_kwargs)

    def test_allows_null_max_repeats(self):
        repository = _RepeatingEventRepositoryStub(
            event_instances=[
                SubjectEventInstanceSummary(id=1, status=EventInstanceStatusChoices.VERIFIED, repeat_index=1),
                SubjectEventInstanceSummary(id=2, status=EventInstanceStatusChoices.COMPLETED, repeat_index=2),
            ],
            max_repeats=None,
        )

        with patch(
            "apps.subject.application.services.add_repeating_event_instance.transaction.atomic",
            return_value=nullcontext(),
        ):
            created_event = AddRepeatingSubjectEventInstanceService(
                repository=repository
            ).execute(
                study_id=1,
                subject_id=20,
                event_definition_id=100,
                actor_user_id=99,
            )

        self.assertEqual(created_event.repeat_index, 3)


class SubjectAddRepeatingEventInstanceViewTests(SimpleTestCase):
    def test_post_success_redirects_to_new_event_and_adds_message(self):
        request = RequestFactory().post("/add-another/")
        request.user = SimpleNamespace(pk=99)
        view = SubjectAddRepeatingEventInstanceView()
        view.service_class = _SuccessfulAddRepeatingService

        with patch("apps.subject.presentation.web.views.repeating_event_instance.messages") as messages:
            response = view.post(
                request,
                study_id=1,
                subject_id=20,
                event_definition_id=100,
            )

        self.assertEqual(response.status_code, 302)
        self.assertEqual(
            response["Location"],
            f"{reverse('subject:subject_detail', kwargs={'study_id': 1, 'subject_id': 20})}?event=55",
        )
        messages.success.assert_called_once()

    def test_post_blocked_redirects_back_and_adds_error_message(self):
        next_url = reverse("subject:subject_detail", kwargs={"study_id": 1, "subject_id": 20})
        request = RequestFactory().post("/add-another/", data={"next": next_url})
        request.user = SimpleNamespace(pk=99)
        view = SubjectAddRepeatingEventInstanceView()
        view.service_class = _BlockedAddRepeatingService

        with patch("apps.subject.presentation.web.views.repeating_event_instance.messages") as messages:
            response = view.post(
                request,
                study_id=1,
                subject_id=20,
                event_definition_id=100,
            )

        self.assertEqual(response.status_code, 302)
        self.assertEqual(response["Location"], next_url)
        messages.error.assert_called_once()


class SubjectRepeatingEventInstanceRepositoryTests(SimpleTestCase):
    def test_create_open_repeating_event_instance_writes_initial_transition_log(self):
        now = datetime(2026, 5, 18, 9, 30, tzinfo=timezone.utc)
        subject = SubjectSnapshot(id=20, study_id=1)
        event_definition = RepeatingEventDefinitionSnapshot(
            id=100,
            study_id=1,
            study_version="1.0",
            code="UNSCHEDULED",
            name="Unscheduled Visit",
            event_type="visit_based",
            max_repeats=None,
        )
        created_model = SimpleNamespace(pk=55, status=EventInstanceStatusChoices.OPEN)

        with (
            patch(
                "apps.subject.infrastructure.repositories.repeating_event_instance."
                "SubjectEventInstance.objects.create",
                return_value=created_model,
            ) as create_event_instance,
            patch(
                "apps.subject.infrastructure.repositories.repeating_event_instance."
                "SubjectEventInstanceTransitionLog.objects.create",
            ) as create_transition_log,
        ):
            created_event = DjangoSubjectRepeatingEventInstanceRepository().create_open_repeating_event_instance(
                subject=subject,
                event_definition=event_definition,
                repeat_index=3,
                actor_user_id=99,
                now=now,
            )

        create_event_instance.assert_called_once()
        create_transition_log.assert_called_once_with(
            study_id=1,
            subject_id=20,
            source_event_instance_id=55,
            target_event_instance_id=None,
            transition_rule_id=None,
            from_event_definition_id=100,
            to_event_definition_id=None,
            from_status="not_created",
            to_status=EventInstanceStatusChoices.OPEN,
            trigger_source="add_repeating_event_instance",
            result="applied",
            reason="repeating_event_instance_created",
            facts_json="{}",
            created_at=now,
            updated_at=now,
            created_by_id=99,
            updated_by_id=99,
        )
        self.assertEqual(created_event.id, 55)
        self.assertEqual(created_event.repeat_index, 3)


class SubjectDetailNavigationRepeatingActionTests(SimpleTestCase):
    def test_repeating_navigation_uses_open_instance_as_parent_and_completed_instances_as_children(self):
        event_items = {
            100: [
                {
                    "id": "10",
                    "event_definition_id": "100",
                    "status": EventInstanceStatusChoices.COMPLETED,
                    "is_repeating": True,
                    "sidebar_label": "AE #1 — Headache",
                },
                {
                    "id": "11",
                    "event_definition_id": "100",
                    "status": EventInstanceStatusChoices.OPEN,
                    "is_repeating": True,
                    "sidebar_label": "AE #2 — Nausea",
                },
                {
                    "id": "12",
                    "event_definition_id": "100",
                    "status": EventInstanceStatusChoices.VERIFIED,
                    "is_repeating": True,
                    "sidebar_label": "AE #3 — Fatigue",
                },
            ]
        }

        navigation = SubjectDetailNavigationMixin._collapse_repeating_event_navigation(event_items)

        self.assertEqual(navigation[0]["id"], "11")
        self.assertEqual([item["id"] for item in navigation[0]["repeat_event_instances"]], ["10"])
        self.assertEqual(navigation[0]["repeat_event_instances"][0]["sidebar_label"], "AE #1 — Headache")

    def test_resolve_repeating_sidebar_label_prefers_form_title_over_date(self):
        completed_at = datetime(2026, 5, 18, 9, 30, tzinfo=timezone.utc)

        label = SubjectDetailNavigationMixin._resolve_repeating_sidebar_label(
            forms=[{"title": "AE #1 — Headache"}],
            completed_at=completed_at,
        )

        self.assertEqual(label, "AE #1 — Headache")

    def test_completed_at_label_uses_active_locale_date_format(self):
        completed_at = datetime(2026, 5, 18, 9, 30, tzinfo=timezone.utc)

        with translation.override("vi"):
            vi_label = SubjectDetailNavigationMixin._format_completed_at_label(completed_at)
        with translation.override("en"):
            en_label = SubjectDetailNavigationMixin._format_completed_at_label(completed_at)

        self.assertEqual(vi_label, "18/05/2026")
        self.assertEqual(en_label, "05/18/2026")

    def test_repeating_child_focus_urls_use_child_event_instance_id(self):
        repeat_event_instances = [
            {
                "id": "10",
                "forms": [
                    {
                        "id": "1",
                        "title": "Vitals",
                    }
                ],
            }
        ]

        navigation = SubjectDetailNavigationMixin._with_repeat_event_focus_urls(
            repeat_event_instances=repeat_event_instances,
            detail_url="/studies/1/subjects/20/",
            add_another_url="/add-another/",
        )

        self.assertEqual(navigation[0]["focus_url"], "/studies/1/subjects/20/?event=10")
        self.assertEqual(
            navigation[0]["forms"][0]["focus_url"],
            "/studies/1/subjects/20/?event=10&form=1",
        )

    def test_readonly_repeating_child_focus_urls_preserve_mode(self):
        event_navigation = [
            {
                "id": "11",
                "forms": [
                    {
                        "id": "1",
                        "title": "Vitals",
                    }
                ],
                "repeat_event_instances": [
                    {
                        "id": "10",
                        "forms": [
                            {
                                "id": "2",
                                "title": "AE #1",
                            }
                        ],
                    }
                ],
            }
        ]
        view = SubjectDetailNavigationMixin()
        view.object = SimpleNamespace(pk=20, study_id=1)
        view.get_study_id = lambda: 1

        for mode in ("verification", "viewonly"):
            with (
                self.subTest(mode=mode),
                patch(
                    "apps.subject.presentation.web.views.detail_navigation.reverse",
                    return_value="/studies/1/subjects/20/",
                ),
            ):
                navigation = view._with_readonly_mode_focus_urls(
                    event_navigation,
                    mode=mode,
                )

                repeat_item = navigation[0]["repeat_event_instances"][0]
                self.assertEqual(
                    navigation[0]["focus_url"],
                    f"/studies/1/subjects/20/?mode={mode}&event=11",
                )
                self.assertEqual(
                    repeat_item["focus_url"],
                    f"/studies/1/subjects/20/?mode={mode}&event=10",
                )
                self.assertEqual(
                    repeat_item["forms"][0]["focus_url"],
                    f"/studies/1/subjects/20/?mode={mode}&event=10&form=2",
                )

    def test_can_add_another_only_for_last_repeating_event_without_open_or_limit(self):
        self.assertFalse(
            SubjectDetailNavigationMixin._can_add_another_repeating_event(
                is_repeating=True,
                is_last_repeat_instance=False,
                has_open_event_instance=False,
                event_count=1,
                max_repeats=None,
            )
        )
        self.assertFalse(
            SubjectDetailNavigationMixin._can_add_another_repeating_event(
                is_repeating=True,
                is_last_repeat_instance=True,
                has_open_event_instance=True,
                event_count=1,
                max_repeats=None,
            )
        )
        self.assertFalse(
            SubjectDetailNavigationMixin._can_add_another_repeating_event(
                is_repeating=True,
                is_last_repeat_instance=True,
                has_open_event_instance=False,
                event_count=2,
                max_repeats=2,
            )
        )
        self.assertTrue(
            SubjectDetailNavigationMixin._can_add_another_repeating_event(
                is_repeating=True,
                is_last_repeat_instance=True,
                has_open_event_instance=False,
                event_count=2,
                max_repeats=None,
            )
        )


class SubjectDetailRepeatingEventFooterTests(SimpleTestCase):
    def test_repeating_add_another_button_renders_disabled_without_url(self):
        request = RequestFactory().get("/subjects/20/?event=55")
        request.user = SimpleNamespace(is_authenticated=False)

        html = render_to_string(
            "subject/includes/subject_detail_page_entry_footer.html",
            {
                "request": request,
                "focused_event": {
                    "is_repeating": True,
                    "add_another_url": "",
                    "add_another_label": "Add Another Unscheduled Visit",
                },
                "is_page_edit_locked": False,
                "datacapture_save_url": "/save/",
                "is_viewing_submitted_version": False,
                "view_current_url": "",
                "is_focused_render_draft_version": False,
                "focused_form": None,
                "event_file_import_url": "",
            },
            request=request,
        )

        self.assertIn("Add Another Unscheduled Visit", html)
        self.assertIn("disabled", html)


class _RepeatingEventRepositoryStub:
    def __init__(self, *, now=None, event_instances=(), max_repeats=None):
        self._now = now or datetime(2026, 5, 18, 9, 30, tzinfo=timezone.utc)
        self.event_instances = list(event_instances)
        self.max_repeats = max_repeats
        self.created_kwargs = None

    def now(self):
        return self._now

    def get_subject_for_update(self, **kwargs):
        return SubjectSnapshot(id=kwargs["subject_id"], study_id=kwargs["study_id"])

    def get_repeating_event_definition_for_update(self, **kwargs):
        return RepeatingEventDefinitionSnapshot(
            id=kwargs["event_definition_id"],
            study_id=kwargs["study_id"],
            study_version="1.0",
            code="UNSCHEDULED",
            name="Unscheduled Visit",
            event_type="visit_based",
            max_repeats=self.max_repeats,
        )

    def list_event_instances_for_update(self, **kwargs):
        return self.event_instances

    def get_next_repeat_index(self, **kwargs):
        return max((event.repeat_index for event in self.event_instances), default=0) + 1

    def create_open_repeating_event_instance(self, **kwargs):
        self.created_kwargs = kwargs
        return CreatedRepeatingEventInstanceSnapshot(
            id=55,
            event_definition_id=kwargs["event_definition"].id,
            event_name=kwargs["event_definition"].name,
            repeat_index=kwargs["repeat_index"],
            status=EventInstanceStatusChoices.OPEN,
        )


class _SuccessfulAddRepeatingService:
    def execute(self, **kwargs):
        return CreatedRepeatingEventInstanceSnapshot(
            id=55,
            event_definition_id=kwargs["event_definition_id"],
            event_name="Unscheduled Visit",
            repeat_index=2,
            status=EventInstanceStatusChoices.OPEN,
        )


class _BlockedAddRepeatingService:
    def execute(self, **kwargs):
        raise CurrentRepeatingEventOpenError()
