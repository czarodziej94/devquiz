import createClient from "openapi-fetch";
import type { paths } from "./schema";

// Browser client. An empty baseUrl means same-origin: requests go to Next.js (/api/*),
// which proxies them to FastAPI. The anonymous-session cookie therefore travels automatically.
export const browserApi = createClient<paths>({ baseUrl: "" });
