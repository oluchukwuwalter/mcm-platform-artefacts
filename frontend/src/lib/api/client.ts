const API_BASE_URL = process.env.NEXT_PUBLIC_API_BASE_URL;

export class ApiError extends Error {
  status: number;
  data: unknown;

  constructor(message: string, status: number, data?: unknown) {
    super(message);
    this.name = "ApiError";
    this.status = status;
    this.data = data;
  }
}

interface ApiRequestOptions extends RequestInit {
  accessToken?: string;
}

function getErrorMessage(data: unknown): string {
  if (!data || typeof data !== "object") {
    return "An unexpected error occurred.";
  }

  const response = data as Record<string, unknown>;

  if (typeof response.detail === "string") {
    return response.detail;
  }

  if (Array.isArray(response.detail)) {
    return response.detail.join(" ");
  }

  for (const value of Object.values(response)) {
    if (typeof value === "string") {
      return value;
    }

    if (Array.isArray(value)) {
      return value.join(" ");
    }
  }

  return "Please check your information and try again.";
}

export async function apiRequest<T>(
  endpoint: string,
  options: ApiRequestOptions = {}
): Promise<T> {
  if (!API_BASE_URL) {
    throw new Error("API configuration is missing.");
  }

  const { accessToken, headers, ...requestOptions } = options;

  const requestHeaders = new Headers(headers);

  if (!(requestOptions.body instanceof FormData)) {
    requestHeaders.set("Content-Type", "application/json");
  }

  requestHeaders.set("Accept", "application/json");

  if (accessToken) {
    requestHeaders.set("Authorization", `Bearer ${accessToken}`);
  }

  let response: Response;

   try {
    const normalisedEndpoint = endpoint.replace(/^\/+/, "");
    const versionedEndpoint = normalisedEndpoint.startsWith("api/v1/")
      ? normalisedEndpoint
      : `api/v1/${normalisedEndpoint}`;

    response = await fetch(
      `${API_BASE_URL.replace(/\/$/, "")}/${versionedEndpoint}`,
      {
        ...requestOptions,
        headers: requestHeaders,
        cache: "no-store",
      }
    );
  } catch {
    throw new ApiError(
      "Unable to connect to the server. Please try again.",
      0
    );
  }

  const responseData = await response.json().catch(() => null);

  if (!response.ok) {
    throw new ApiError(
      getErrorMessage(responseData),
      response.status,
      responseData
    );
  }

  return responseData as T;
}