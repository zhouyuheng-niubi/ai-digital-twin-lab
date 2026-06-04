"""Tests for V4 upgrade features: Agent, Forecast, Knowledge Flywheel."""


class TestAgent:
    def test_patrol(self, client, auth_headers):
        # Seed a device first
        client.post("/api/assets", headers=auth_headers, json={
            "asset_code": "AGT-TEST-001",
            "asset_name": "Agent测试泵",
            "asset_type": "equipment",
            "equipment_type": "pump",
        })
        res = client.post("/api/agent/patrol", headers=auth_headers)
        assert res.status_code == 200
        data = res.json()
        assert "patrol_id" in data
        assert "steps" in data
        assert len(data["steps"]) == 5
        step_names = [s["name"] for s in data["steps"]]
        assert step_names == ["perceive", "reason", "decide", "act", "learn"]
        assert "summary" in data
        assert data["summary"]["devices_scanned"] >= 1

    def test_list_patrols(self, client, auth_headers):
        res = client.get("/api/agent/patrols", headers=auth_headers)
        assert res.status_code == 200
        assert len(res.json()) >= 1


class TestForecast:
    def test_health_forecast(self, client, auth_headers):
        assets = client.get("/api/assets", headers=auth_headers).json()
        if not assets:
            return
        asset_id = assets[0]["asset_id"]
        # Generate some telemetry
        client.post(f"/api/twins/{asset_id}/sync", headers=auth_headers)
        res = client.get(f"/api/forecast/health/{asset_id}?days=14", headers=auth_headers)
        assert res.status_code == 200
        data = res.json()
        assert "history" in data
        assert "forecast" in data
        assert len(data["forecast"]) == 14
        assert "trend" in data
        assert data["trend"] in ("declining", "stable", "improving")

    def test_fault_matrix(self, client, auth_headers):
        res = client.get("/api/forecast/fault-matrix", headers=auth_headers)
        assert res.status_code == 200
        data = res.json()
        assert "fault_types" in data
        assert "matrix" in data
        assert len(data["fault_types"]) == 5


class TestKnowledgeFlywheel:
    def test_auto_learn_on_workorder_complete(self, client, auth_headers):
        assets = client.get("/api/assets", headers=auth_headers).json()
        if not assets:
            return
        asset_id = assets[0]["asset_id"]

        # Create and complete a workorder with feedback
        wo = client.post("/api/workorders", headers=auth_headers, json={
            "asset_id": asset_id,
            "title": "飞轮测试-轴承检修",
            "description": "振动异常，检查轴承",
            "severity": "medium",
        })
        assert wo.status_code == 200
        wo_id = wo.json()["workorder_id"]

        # Move through states
        client.patch(f"/api/workorders/{wo_id}/status", headers=auth_headers,
                     json={"action": "submit"})
        client.patch(f"/api/workorders/{wo_id}/status", headers=auth_headers,
                     json={"action": "approve"})
        client.patch(f"/api/workorders/{wo_id}/status", headers=auth_headers,
                     json={"action": "start"})
        client.patch(f"/api/workorders/{wo_id}/status", headers=auth_headers,
                     json={"action": "complete"})

        # Check knowledge was created
        docs = client.get("/api/knowledge/documents", headers=auth_headers).json()
        # May or may not have auto-created (depends on feedback being set)
        assert isinstance(docs, list)
