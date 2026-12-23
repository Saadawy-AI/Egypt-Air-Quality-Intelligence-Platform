from notifications.platform_collector import registered_service_sample


def test_registered_service_uses_observed_docker_container_sample():
    sample = ("running", "healthy", 1, 12.5, 1024, "Up 2 minutes", "container-id")
    assert registered_service_sample({"streamlit": sample}, "streamlit") == sample


def test_registered_service_without_container_is_explicitly_missing():
    state = registered_service_sample({}, "streamlit-operations")
    assert state[0] == "missing"
    assert state[1] == "unhealthy"
    assert state[5] == "Container absent from Docker inventory"
    assert state[6] == ""


def test_disabled_services_are_not_part_of_expected_registry_selection():
    # The collector queries service_registry WHERE is_enabled; no disabled
    # service code is passed to registered_service_sample.
    current = {
        "spark-silver": ("exited", "unhealthy", None, None, None, "Exited", "id")
    }
    assert registered_service_sample(current, "spark-silver")[0] == "exited"
    assert registered_service_sample({}, "spark-silver")[0] == "missing"


def test_compose_project_is_discovered_from_collector_container(monkeypatch):
    import notifications.platform_collector as collector

    monkeypatch.setattr(collector, "PROJECT", None)
    containers = [
        {
            "Labels": {
                "com.docker.compose.project": "eaqi-v2-full",
                "com.docker.compose.service": "platform-collector",
            }
        },
        {
            "Labels": {
                "com.docker.compose.project": "other-project",
                "com.docker.compose.service": "web",
            }
        },
    ]
    assert collector.resolve_compose_project(containers) == "eaqi-v2-full"


def test_compose_project_requires_explicit_selection_when_ambiguous(monkeypatch):
    import pytest
    import notifications.platform_collector as collector

    monkeypatch.setattr(collector, "PROJECT", None)
    containers = [
        {
            "Labels": {
                "com.docker.compose.project": project,
                "com.docker.compose.service": "platform-collector",
            }
        }
        for project in ("project-a", "project-b")
    ]
    with pytest.raises(RuntimeError, match="COMPOSE_PROJECT_NAME"):
        collector.resolve_compose_project(containers)


def test_explicit_compose_project_takes_precedence(monkeypatch):
    import notifications.platform_collector as collector

    monkeypatch.setattr(collector, "PROJECT", "configured-project")
    assert collector.resolve_compose_project([]) == "configured-project"
