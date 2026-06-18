"""
Load test scenarios for the forum/board API.

Scenarios:
  1. BrowseUser       — read-heavy browsing of boards, threads, posts
  2. ContentCreator   — creates boards, threads, posts sequentially
  3. NewsUser         — reads and creates news articles
  4. ForumPoster      — realistic forum session: browse → read → reply
  5. DataSeeder       — stress-tests factory/seed endpoints
  6. MixedUser        — full realistic flow: browse, read news, occasionally post

Run:
  locust -f locustfile.py --host http://localhost:8111
"""

import random
from locust import HttpUser, between, task
from faker import Faker

fake = Faker()

AUTH_EMAIL = "admin@example.com"
AUTH_PASSWORD = "admin"


class AuthenticatedUser(HttpUser):
    abstract = True

    def on_start(self):
        resp = self.client.post(
            "/api/auth/login",
            json={"email": AUTH_EMAIL, "password": AUTH_PASSWORD},
            name="/api/auth/login",
        )
        if not resp.ok:
            resp.failure(f"Login failed: {resp.status_code}")
            return
        body = resp.json()
        token = (
            body.get("token")
            or body.get("accessToken")
            or (body.get("payload") or {}).get("token")
            or (body.get("data") or {}).get("token")
        )
        if token:
            self.client.headers["Authorization"] = f"Bearer {token}"


# ---------------------------------------------------------------------------
# Scenario 1: BrowseUser
# Simulates a passive reader navigating boards, threads, and individual posts.
# High weight → largest share of virtual users.
# ---------------------------------------------------------------------------
class BrowseUser(AuthenticatedUser):
    wait_time = between(1, 3)
    weight = 4

    @task(4)
    def list_boards(self):
        page = random.randint(0, 3)
        self.client.get(f"/boards/all?page={page}&limit=20", name="/boards/all")

    @task(3)
    def get_board(self):
        board_id = random.randint(1, 50)
        self.client.get(f"/boards/{board_id}", name="/boards/{id}")

    @task(4)
    def list_threads_in_board(self):
        board_id = random.randint(1, 50)
        self.client.get(
            f"/threads/getThreadsInBoard/{board_id}?page=0&limit=20",
            name="/threads/getThreadsInBoard/{id}",
        )

    @task(3)
    def list_all_threads(self):
        page = random.randint(0, 5)
        self.client.get(f"/threads/all?page={page}&limit=20", name="/threads/all")

    @task(5)
    def list_posts_in_thread(self):
        thread_id = random.randint(1, 200)
        self.client.get(
            f"/posts/getPostsInThread/{thread_id}?page=0&limit=20",
            name="/posts/getPostsInThread/{id}",
        )

    @task(2)
    def get_post(self):
        post_id = random.randint(1, 1000)
        self.client.get(f"/posts/{post_id}", name="/posts/{id}")

    @task(2)
    def list_all_posts(self):
        page = random.randint(0, 5)
        self.client.get(f"/posts/all?page={page}&limit=20", name="/posts/all")


# ---------------------------------------------------------------------------
# Scenario 2: ContentCreator
# Creates boards, then threads, then replies — sequential content flow.
# ---------------------------------------------------------------------------
class ContentCreator(AuthenticatedUser):
    wait_time = between(2, 6)
    weight = 1

    def on_start(self):
        super().on_start()
        self.board_id: int | None = None
        self.thread_id: int | None = None
        self.user_id = random.randint(1, 500)
        self.author = fake.name()

    @task(1)
    def create_board(self):
        resp = self.client.post(
            "/boards/create",
            json={"name": fake.word().capitalize() + " Board"},
            name="/boards/create",
        )
        if resp.ok:
            payload = resp.json().get("payload")
            if payload:
                self.board_id = payload["id"]

    @task(3)
    def create_thread(self):
        board_id = self.board_id or random.randint(1, 50)
        resp = self.client.post(
            "/threads/create",
            json={
                "title": fake.sentence(nb_words=random.randint(4, 8)).rstrip("."),
                "boardId": board_id,
                "post": {
                    "content": fake.paragraph(nb_sentences=random.randint(2, 5)),
                    "author": self.author,
                    "userId": self.user_id,
                },
            },
            name="/threads/create",
        )
        if resp.ok:
            payload = resp.json().get("payload")
            if payload:
                self.thread_id = payload["id"]

    @task(5)
    def create_post(self):
        thread_id = self.thread_id or random.randint(1, 200)
        self.client.post(
            "/posts/create",
            json={
                "threadId": thread_id,
                "content": fake.paragraph(nb_sentences=random.randint(1, 4)),
                "author": self.author,
                "userId": self.user_id,
            },
            name="/posts/create",
        )

    @task(1)
    def create_news(self):
        self.client.post(
            "/news/create",
            json={
                "title": fake.sentence(nb_words=6).rstrip("."),
                "author": self.author,
                "content": fake.text(max_nb_chars=800),
            },
            name="/news/create",
        )


# ---------------------------------------------------------------------------
# Scenario 3: NewsUser
# Focuses on the news section — paginated listing and individual article reads.
# ---------------------------------------------------------------------------
class NewsUser(AuthenticatedUser):
    wait_time = between(2, 5)
    weight = 2

    @task(5)
    def list_news(self):
        page = random.randint(0, 4)
        self.client.get(f"/news/all?page={page}&limit=20", name="/news/all")

    @task(3)
    def read_article(self):
        news_id = random.randint(1, 200)
        self.client.get(f"/news/{news_id}", name="/news/{id}")

    @task(1)
    def publish_article(self):
        self.client.post(
            "/news/create",
            json={
                "title": fake.sentence(nb_words=7).rstrip("."),
                "author": fake.name(),
                "content": fake.text(max_nb_chars=1000),
                "imgUrl": f"https://picsum.photos/seed/{random.randint(1,9999)}/800/400",
            },
            name="/news/create",
        )

    @task(1)
    def delete_article(self):
        news_id = random.randint(1, 100)
        self.client.delete(f"/news/{news_id}", name="/news/{id} [DELETE]")


# ---------------------------------------------------------------------------
# Scenario 4: ForumPoster
# Realistic forum session: lands on a board, reads threads, picks one, replies.
# ---------------------------------------------------------------------------
class ForumPoster(AuthenticatedUser):
    wait_time = between(2, 7)
    weight = 2

    def on_start(self):
        super().on_start()
        self.author = fake.name()
        self.user_id = random.randint(1, 500)
        self.active_thread_ids: list[int] = []

    @task(3)
    def session_browse_then_reply(self):
        # Step 1 — pick a board
        resp = self.client.get("/boards/all?limit=10", name="/boards/all")
        if not resp.ok:
            return
        boards = resp.json().get("payload", {}).get("content", [])
        if not boards:
            return

        board = random.choice(boards)

        # Step 2 — list threads in that board
        resp2 = self.client.get(
            f"/threads/getThreadsInBoard/{board['id']}?limit=20",
            name="/threads/getThreadsInBoard/{id}",
        )
        if not resp2.ok:
            return
        threads = resp2.json().get("payload", {}).get("content", [])
        if not threads:
            return

        thread = random.choice(threads)
        self.active_thread_ids.append(thread["id"])

        # Step 3 — read posts in that thread
        self.client.get(
            f"/posts/getPostsInThread/{thread['id']}?limit=20",
            name="/posts/getPostsInThread/{id}",
        )

        # Step 4 — occasionally reply
        if random.random() < 0.4:
            self.client.post(
                "/posts/create",
                json={
                    "threadId": thread["id"],
                    "content": fake.paragraph(nb_sentences=random.randint(1, 3)),
                    "author": self.author,
                    "userId": self.user_id,
                },
                name="/posts/create",
            )

    @task(1)
    def start_new_thread(self):
        board_id = random.randint(1, 50)
        self.client.post(
            "/threads/create",
            json={
                "title": fake.sentence(nb_words=random.randint(4, 9)).rstrip("."),
                "boardId": board_id,
                "post": {
                    "content": fake.paragraph(nb_sentences=random.randint(3, 6)),
                    "author": self.author,
                    "userId": self.user_id,
                },
            },
            name="/threads/create",
        )

    @task(1)
    def view_thread_directly(self):
        thread_id = random.randint(1, 300)
        self.client.get(f"/threads/{thread_id}", name="/threads/{id}")


# ---------------------------------------------------------------------------
# Scenario 5: DataSeeder
# Hammers the factory/seed endpoints to test bulk data generation under load.
# ---------------------------------------------------------------------------
class DataSeeder(AuthenticatedUser):
    wait_time = between(3, 10)
    weight = 1

    @task(3)
    def seed_users(self):
        count = random.randint(5, 30)
        self.client.post(
            "/fakers/userFactory",
            json={"users": count},
            name="/fakers/userFactory",
        )

    @task(2)
    def seed_boards(self):
        count = random.randint(1, 10)
        self.client.get(f"/boards/boardFactory/{count}", name="/boards/boardFactory/{count}")

    @task(2)
    def seed_news(self):
        count = random.randint(5, 20)
        self.client.get(f"/news/startNewsFactory/{count}", name="/news/startNewsFactory/{count}")

    @task(2)
    def fill_thread_with_posts(self):
        thread_id = random.randint(1, 100)
        count = random.randint(5, 30)
        self.client.get(
            f"/posts/fillThread/{thread_id}/{count}",
            name="/posts/fillThread/{id}/{count}",
        )

    @task(1)
    def generate_fake_board(self):
        self.client.get("/boards/generateFakeBoard", name="/boards/generateFakeBoard")

    @task(1)
    def generate_fake_thread(self):
        self.client.get("/threads/generateFakeThread", name="/threads/generateFakeThread")

    @task(1)
    def generate_fake_post(self):
        self.client.get("/posts/generateFakePost", name="/posts/generateFakePost")

    @task(1)
    def generate_fake_user(self):
        self.client.get("/fakers/generate", name="/fakers/generate")

    @task(1)
    def list_all_users(self):
        page = random.randint(0, 5)
        self.client.get(f"/fakers/all?page={page}&limit=20", name="/fakers/all")


# ---------------------------------------------------------------------------
# Scenario 6: MixedUser
# Full realistic session: reads news, browses boards, reads threads,
# and occasionally creates content. Represents the average logged-in user.
# ---------------------------------------------------------------------------
class MixedUser(AuthenticatedUser):
    wait_time = between(1, 5)
    weight = 3

    def on_start(self):
        super().on_start()
        self.author = fake.name()
        self.user_id = random.randint(1, 500)
        self.known_thread_ids: list[int] = []

    @task(4)
    def browse_boards_and_threads(self):
        resp = self.client.get("/boards/all?limit=10", name="/boards/all")
        if not resp.ok:
            return
        boards = resp.json().get("payload", {}).get("content", [])
        if not boards:
            return

        board = random.choice(boards)
        resp2 = self.client.get(
            f"/threads/getThreadsInBoard/{board['id']}?limit=20",
            name="/threads/getThreadsInBoard/{id}",
        )
        if resp2.ok:
            threads = resp2.json().get("payload", {}).get("content", [])
            for t in threads[:3]:
                self.known_thread_ids.append(t["id"])

    @task(3)
    def read_thread(self):
        thread_id = (
            random.choice(self.known_thread_ids)
            if self.known_thread_ids
            else random.randint(1, 200)
        )
        self.client.get(
            f"/posts/getPostsInThread/{thread_id}?limit=20",
            name="/posts/getPostsInThread/{id}",
        )

    @task(2)
    def read_news(self):
        self.client.get("/news/all?limit=10", name="/news/all")
        news_id = random.randint(1, 100)
        self.client.get(f"/news/{news_id}", name="/news/{id}")

    @task(1)
    def post_reply(self):
        thread_id = (
            random.choice(self.known_thread_ids)
            if self.known_thread_ids
            else random.randint(1, 200)
        )
        self.client.post(
            "/posts/create",
            json={
                "threadId": thread_id,
                "content": fake.paragraph(nb_sentences=random.randint(1, 3)),
                "author": self.author,
                "userId": self.user_id,
            },
            name="/posts/create",
        )

    @task(1)
    def create_thread(self):
        board_id = random.randint(1, 50)
        resp = self.client.post(
            "/threads/create",
            json={
                "title": fake.sentence(nb_words=random.randint(4, 7)).rstrip("."),
                "boardId": board_id,
                "post": {
                    "content": fake.paragraph(nb_sentences=random.randint(2, 4)),
                    "author": self.author,
                    "userId": self.user_id,
                },
            },
            name="/threads/create",
        )
        if resp.ok:
            payload = resp.json().get("payload")
            if payload:
                self.known_thread_ids.append(payload["id"])
