import createClient from "openapi-fetch";

import type { paths } from "./generated/schema";
import { API_BASE } from "./base";

const baseUrl = API_BASE;

export const api = createClient<paths>({ baseUrl });
