from core.max_infra.state_db import StateDB


def test_persisted_task_records_and_restart_recovery(tmp_path):
    path = tmp_path / "max_state.db"
    with StateDB(path) as db:
        db.create_task("live-1", "browser_control", payload={"tool": "browser_control"})
        db.update_task_status("live-1", "RUNNING", {"tool": "browser_control"})
        db.create_task("done-1", "open_app", payload={"tool": "open_app"})
        db.update_task_status("done-1", "COMPLETED")

    with StateDB(path) as db:
        assert db.recover_interrupted_tasks() == 1
        assert db.get_task("live-1")["status"] == "INTERRUPTED"
        assert db.get_task("done-1")["status"] == "COMPLETED"
        assert [task["task_id"] for task in db.list_tasks(status="INTERRUPTED")] == ["live-1"]
