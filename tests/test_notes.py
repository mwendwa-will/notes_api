def test_create_note(client, test_user_token):
    response = client.post(
        "/notes/",
        json={"title": "Test Note", "content": "This is a test note", "tags": ["test"]},
        headers={"Authorization": f"Bearer {test_user_token}"},
    )
    assert response.status_code == 200
    data = response.json()
    assert data["title"] == "Test Note"
    assert data["id"] is not None

def test_read_notes(client, test_user_token):
    response = client.get(
        "/notes/",
        headers={"Authorization": f"Bearer {test_user_token}"},
    )
    assert response.status_code == 200
    assert isinstance(response.json(), list)
    assert len(response.json()) > 0

def test_update_note_versioning(client, test_user_token):
    # Create
    create_res = client.post(
        "/notes/",
        json={"title": "Original Title", "content": "Original Content"},
        headers={"Authorization": f"Bearer {test_user_token}"},
    )
    note_id = create_res.json()["id"]
    
    # Update
    client.put(
        f"/notes/{note_id}",
        json={"title": "Updated Title", "content": "Updated Content"},
        headers={"Authorization": f"Bearer {test_user_token}"},
    )
    
    # Check History
    history_res = client.get(
        f"/notes/{note_id}/history",
        headers={"Authorization": f"Bearer {test_user_token}"},
    )
    assert history_res.status_code == 200
    versions = history_res.json()
    assert len(versions) == 1
    assert versions[0]["title"] == "Original Title"

def test_delete_note(client, test_user_token):
    # Create
    create_res = client.post(
        "/notes/",
        json={"title": "To Delete", "content": "Delete me"},
        headers={"Authorization": f"Bearer {test_user_token}"},
    )
    note_id = create_res.json()["id"]
    
    # Delete
    del_res = client.delete(
        f"/notes/{note_id}",
        headers={"Authorization": f"Bearer {test_user_token}"},
    )
    assert del_res.status_code == 200
    
    # Try to get
    get_res = client.get(
        f"/notes/{note_id}",
        headers={"Authorization": f"Bearer {test_user_token}"},
    )
    assert get_res.status_code == 404
