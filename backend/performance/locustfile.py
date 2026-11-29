
import uuid

from locust import HttpUser, task, between
from locust.exception import StopUser


class CookingNexusUser(HttpUser):

    wait_time = between(1, 3)

 

    def on_start(self):
        email = f"loadtest-{uuid.uuid4().hex}@example.com"
        password = "LoadTestPassword123!"

        response = self.client.post(
            "/auth/register",
            json={
                "email": email,
                "password": password,
                "display_name": "Performance Test"
            },
            name="Register"
        )

        if response.status_code not in (200, 201):
            print(
                f"Registration failed: "
                f"{response.status_code} {response.text}"
            )
            raise StopUser()

        response = self.client.post(
            "/auth/login",
            json={
                "email": email,
                "password": password
            },
            name="Login"
        )

        if response.status_code != 200:
            print(
                f"Login failed: "
                f"{response.status_code} {response.text}"
            )
            raise StopUser()

        response = self.client.get(
            "/me",
            name="Verify session"
        )

        if response.status_code != 200:
            print(
                f"Session failed: "
                f"{response.status_code} {response.text}"
            )
            raise StopUser()




    @task(5)
    def discover(self):
        with self.client.post(
            "/recipes/discover",
            json={},
            name="Discover recipes",
            catch_response=True
        ) as response:

            if response.status_code != 200:
                response.failure(
                    f"HTTP {response.status_code}: "
                    f"{response.text}"
                )

    @task(4)
    def pantry(self):
        self.client.get("/pantry")

    @task(3)
    def shopping(self):
        self.client.get("/shopping-list")

    @task(2)
    def favorites(self):
        self.client.get("/favorites")

    @task(2)
    def notifications(self):
        self.client.get("/notifications")

    @task(1)
    def community(self):
        self.client.get("/community/recipes")

    @task(1)
    def profile(self):
        self.client.get("/me")
