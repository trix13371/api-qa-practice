"""Closed-loop authenticated CRUD with per-user data and semantic response checks."""
from uuid import uuid4

from locust import HttpUser, between, task
from locust.exception import StopUser

from performance.target import require_local_target


class TaskUser(HttpUser):
    wait_time = between(0.1, 0.3)

    def on_start(self):
        require_local_target(self.host)
        self.client.max_redirects = 0
        self.pending = set()
        credentials = {"username": "load_" + uuid4().hex[:16], "password": "Synthetic_load_password_123!"}
        with self.client.post("/users", json=credentials, catch_response=True, timeout=5) as response:
            if response.status_code != 201:
                response.failure("Synthetic registration failed")
                raise StopUser()
        with self.client.post("/auth/login", json=credentials, catch_response=True, timeout=5) as response:
            if response.status_code != 200 or not isinstance(response.json().get("access_token"), str):
                response.failure("Synthetic login failed")
                raise StopUser()
            self.client.headers["Authorization"] = "Bearer " + response.json()["access_token"]

    @task
    def task_lifecycle(self):
        title = "Load " + uuid4().hex[:12]
        with self.client.post("/tasks", json={"title": title}, catch_response=True, timeout=5) as response:
            if response.status_code != 201:
                response.failure("Task creation failed")
                return
            body = response.json()
            if type(body.get("id")) is not int or body.get("title") != title or body.get("completed") is not False:
                response.failure("Created task contract mismatch")
                return
            task_id = body["id"]
            self.pending.add(task_id)
        try:
            with self.client.patch(f"/tasks/{task_id}", name="/tasks/[id]", json={"completed": True},
                                   catch_response=True, timeout=5) as response:
                if response.status_code != 200 or response.json().get("completed") is not True:
                    response.failure("Task update/read-back mismatch")
            with self.client.get(f"/tasks/{task_id}", name="/tasks/[id]", catch_response=True, timeout=5) as response:
                if response.status_code != 200 or response.json() != {"id": task_id, "title": title, "completed": True}:
                    response.failure("Stored task differs from the completed task")
            with self.client.get("/tasks?completed=true&limit=1", name="/tasks?completed=true",
                                 catch_response=True, timeout=5) as response:
                if response.status_code != 200 or response.json() != [{"id": task_id, "title": title, "completed": True}]:
                    response.failure("Filtered list leaked or lost the current user's task")
        finally:
            self.delete_pending(task_id)
        with self.client.get(f"/tasks/{task_id}", name="/tasks/[deleted]", catch_response=True, timeout=5) as response:
            if response.status_code == 404:
                response.success()  # A verified deletion is an expected HTTP 404, not a load error.
            else:
                response.failure("Deleted task is still accessible")

    def delete_pending(self, task_id):
        with self.client.delete(f"/tasks/{task_id}", name="/tasks/[id]", catch_response=True, timeout=5) as response:
            if response.status_code == 204 and not response.content:
                self.pending.discard(task_id)
            else:
                response.failure("Task deletion failed")

    def on_stop(self):
        for task_id in list(self.pending):
            self.delete_pending(task_id)
