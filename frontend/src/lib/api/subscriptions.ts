import { apiRequest } from "@/lib/api/client";

/* SUBSCRIPTION PLAN */

export interface SubscriptionPlan {
  id: string;
  code: string;
  name: string;
  description: string;
  display_order: number;
}

/* SUBSCRIPTION VERSION */

export interface SubscriptionVersion {
  id: string;
  version_number: number;
  billing_interval: "ANNUAL";
  minimum_members: number;
  maximum_members: number | null;
  effective_from: string;
  effective_to: string | null;
}

/* SUBSCRIPTION PRICING */

export interface SubscriptionPricing {
  currency: string;
  price_per_member: string;
  minimum_annual_commitment: string;
  effective_from: string;
  effective_to: string | null;
}

/* SUBSCRIPTION ENTITLEMENTS */

export interface SubscriptionEntitlement {
  key: string;
  name: string;
  description: string;
  value_type: string;
  value: string | number | boolean | null;
}

/* SUBSCRIPTION CATALOGUE ITEM */

export interface SubscriptionCatalogueItem {
  plan: SubscriptionPlan;
  version: SubscriptionVersion;
  pricing: SubscriptionPricing;
  entitlements: SubscriptionEntitlement[];
}

/* SUBSCRIPTION CATALOGUE RESPONSE */

export interface SubscriptionCatalogueResponse {
  currency: string;
  effective_date: string;
  billing_interval: "ANNUAL";
  count: number;
  results: SubscriptionCatalogueItem[];
}

/* PLAN SELECTION RESPONSE */

export interface PlanSelectionResponse {
  reference: string;
  status: string;

  plan: {
    code: string;
    name: string;
    version: number;
  };

  billing: {
    interval: string;
    currency: string;
    price_per_member: string;
    minimum_annual_commitment: string;
  };

  expires_at: string;
}

/* GET SUBSCRIPTION CATALOGUE */

export async function getSubscriptionCatalogue(
  currency: string
): Promise<SubscriptionCatalogueResponse> {
  const query = new URLSearchParams({
    currency: currency.toUpperCase(),
  });

  return apiRequest<SubscriptionCatalogueResponse>(
    `billing/catalogue/?${query.toString()}`,
    {
      method: "GET",
    }
  );
}

/* SELECT SUBSCRIPTION PLAN */

export async function selectSubscriptionPlan(
  planVersionId: string,
  currency: string
): Promise<PlanSelectionResponse> {
  return apiRequest<PlanSelectionResponse>(
    "billing/plan-selections/",
    {
      method: "POST",
      body: JSON.stringify({
        plan_version_id: planVersionId,
        currency: currency.toUpperCase(),
      }),
    }
  );
}
