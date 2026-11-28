from urllib.parse import quote
import requests
from app.config import settings


class SupabaseStorage:

    def __init__(self):
        self.url = settings.SUPABASE_URL.rstrip("/")
        self.key = settings.SUPABASE_SERVICE_KEY
        self.bucket = settings.SUPABASE_BUCKET
        self.headers = {
            "Authorization": f"Bearer {self.key}",
            "apikey": self.key,
        }

    def upload(self, key: str, file_obj, content_type: str) -> str:
        """
        Upload file to Supabase Storage.

        Returns the storage key (not a URL) for privacy.
        Signed URLs should be generated separately via create_signed_url().
        """
        upload_url = f"{self.url}/storage/v1/object/{self.bucket}/{quote(key)}"
        file_data = file_obj.read()
        headers = {
            **self.headers,
            "Content-Type": content_type,
            "x-upsert": "true",
        }
        response = requests.post(upload_url, headers=headers, data=file_data)
        if response.status_code not in (200, 201):
            raise Exception(f"Supabase upload failed: {response.status_code} {response.text}")
        # Return the storage key, not a URL, for privacy
        return key

    def delete(self, key: str) -> bool:
        """Delete file from Supabase Storage."""
        delete_url = f"{self.url}/storage/v1/object/{self.bucket}/{quote(key)}"
        response = requests.delete(delete_url, headers=self.headers)
        return response.status_code in (200, 204)

    def create_signed_url(self, key: str, expires_in: int = 3600) -> str:
        """
        Create a time-limited signed URL for private file access.

        Args:
            key: Storage key (e.g., "user_id/uuid_filename.pdf")
            expires_in: URL expiration time in seconds (default: 1 hour)

        Returns:
            Signed URL that grants temporary access without authentication.

        Raises:
            Exception: If signed URL creation fails.
        """
        sign_url = f"{self.url}/storage/v1/object/sign/{self.bucket}/{quote(key)}"
        response = requests.post(
            sign_url,
            headers=self.headers,
            json={"expiresIn": str(expires_in)},
        )
        if response.status_code not in (200, 201):
            raise Exception(
                f"Failed to create signed URL: {response.status_code} {response.text}"
            )
        data = response.json()
        signed_url = data.get("signedURL")
        if not signed_url:
            raise Exception("Signed URL not found in response")
        # Supabase returns a relative path. Two formats have been observed:
        #   - /object/sign/{bucket}/{key}?token=...        (no /storage/v1 prefix)
        #   - /storage/v1/object/sign/{bucket}/{key}?token=...  (full path)
        # In both cases we need an absolute URL with the /storage/v1 API segment.
        if signed_url.startswith("/"):
            if signed_url.startswith("/storage/v1"):
                return f"{self.url}{signed_url}"
            else:
                return f"{self.url}/storage/v1{signed_url}"
        return signed_url

    def download_private(self, key: str) -> bytes:
        """
        Download a file using authenticated service credentials.

        Use this for backend operations like resume analysis.
        Does not require public bucket access.

        Args:
            key: Storage key (e.g., "user_id/uuid_filename.pdf")

        Returns:
            File contents as bytes.

        Raises:
            Exception: If download fails.
        """
        download_url = f"{self.url}/storage/v1/object/{self.bucket}/{quote(key)}"
        response = requests.get(download_url, headers=self.headers, timeout=30)
        if response.status_code != 200:
            raise Exception(
                f"Failed to download file: {response.status_code} {response.text}"
            )
        return response.content

    def parse_legacy_url(self, url: str) -> str | None:
        """
        Extract storage key from a legacy public URL.

        Validates that the URL belongs to our Supabase project and bucket.

        Args:
            url: Legacy public URL like "https://project.supabase.co/storage/v1/object/public/bucket/key"

        Returns:
            Storage key if URL is valid and belongs to our bucket, None otherwise.
        """
        if not url or not url.startswith("http"):
            return None

        # Expected format: {url}/storage/v1/object/public/{bucket}/{key}
        prefix = f"{self.url}/storage/v1/object/public/{self.bucket}/"
        if not url.startswith(prefix):
            return None

        # Extract key after bucket prefix
        return url[len(prefix):]

    def get_public_url(self, key: str) -> str:
        """
        Get public URL for a file.

        DEPRECATED: Use create_signed_url() instead for privacy.
        This method is kept only for backward compatibility during transition.
        """
        return f"{self.url}/storage/v1/object/public/{self.bucket}/{quote(key)}"


# Module-level instance
_storage_instance = None


def get_storage() -> SupabaseStorage:
    global _storage_instance
    if _storage_instance is None:
        _storage_instance = SupabaseStorage()
    return _storage_instance
