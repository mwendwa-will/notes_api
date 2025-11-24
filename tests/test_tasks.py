from unittest.mock import patch

def test_export_notes(client, test_user_token):
    with patch("app.tasks.export_notes_to_pdf.delay") as mock_task:
        mock_task.return_value.id = "mock-task-id"
        
        response = client.post(
            "/notes/export",
            headers={"Authorization": f"Bearer {test_user_token}"},
        )
        
        assert response.status_code == 200
        assert response.json()["task_id"] == "mock-task-id"
        mock_task.assert_called_once()
