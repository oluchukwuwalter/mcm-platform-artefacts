
import { apiRequest } from "@/lib/api/client";
import { getAccessToken } from "@/lib/auth/auth";

/**
 * Organisation application draft fields.
 */
export interface OrganisationApplicationData {
  applicant_name?: string;
  applicant_phone?: string;

  legal_name?: string;
  display_name?: string;
  requested_slug?: string;
  organisation_type?: string;
  registration_number?: string;

  description?: string;
  short_description?: string;

  contact_email?: string;
  contact_phone?: string;
  website_url?: string;

  timezone?: string;
  default_currency?: string;

  [key: string]: string | undefined;
}

/**
 * Normalised draft returned to frontend components.
 */
export interface OrganisationApplicationDraft {
  id: string;
  status: "DRAFT" | "SUBMITTED";
  data: OrganisationApplicationData;
  created_at?: string;
  updated_at?: string;
}

/**
 * Django draft API response.
 */
interface OrganisationApplicationDraftAPIResponse {
  message: string;
  draft: OrganisationApplicationDraft;
}

/**
 * Draft validation result.
 */
export interface OrganisationApplicationValidation {
  draft_id: string;
  is_complete: boolean;
  errors: Record<string, string[]>;
}

/**
 * Django validation API response.
 */
interface OrganisationApplicationValidationAPIResponse {
  message: string;
  validation: OrganisationApplicationValidation;
}

/**
 * Obtain authenticated applicant access token.
 */
function requireAccessToken(): string {
  const token = getAccessToken();

  if (!token) {
    throw new Error(
      "Your session has expired. Please log in again."
    );
  }

  return token;
}

/**
 * Retrieve or initialise the authenticated applicant's draft.
 *
 * GET /api/v1/organisations/applications/draft/
 */
export async function getOrganisationApplicationDraft():
Promise<OrganisationApplicationDraft> {

  const accessToken = requireAccessToken();

  const response =
    await apiRequest<OrganisationApplicationDraftAPIResponse>(
      "organisations/applications/draft/",
      {
        method: "GET",
        accessToken,
      }
    );

  return response.draft;
}

/**
 * Save or update an applicant's draft.
 *
 * PATCH /api/v1/organisations/applications/draft/
 */
export async function saveOrganisationApplicationDraft(
  data: Partial<OrganisationApplicationData>
): Promise<OrganisationApplicationDraft> {

  const accessToken = requireAccessToken();

  const response =
    await apiRequest<OrganisationApplicationDraftAPIResponse>(
      "organisations/applications/draft/",
      {
        method: "PATCH",
        accessToken,
        body: JSON.stringify(data),
      }
    );

  return response.draft;
}

/**
 * Validate completeness of the saved draft.
 *
 * POST /api/v1/organisations/applications/draft/validate/
 *
 * This does not submit the application.
 */
export async function validateOrganisationApplicationDraft():
Promise<OrganisationApplicationValidation> {

  const accessToken = requireAccessToken();

  const response =
    await apiRequest<OrganisationApplicationValidationAPIResponse>(
      "organisations/applications/draft/validate/",
      {
        method: "POST",
        accessToken,
        body: JSON.stringify({}),
      }
    );

  return response.validation;
}