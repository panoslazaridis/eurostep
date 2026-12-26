import { searchRows } from "../lib/search-index";

export const GET = () => Response.json(searchRows());
