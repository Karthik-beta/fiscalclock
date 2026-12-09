// SPDX-FileCopyrightText: The fiscalclock contributors
// SPDX-License-Identifier: MIT OR Apache-2.0
import { defineRouteMiddleware } from "@astrojs/starlight/route-data";
import { markdownCopyOf } from "./markdown-copy.ts";
import { HIDDEN_PAGES } from "./paths.ts";
import { structuredData } from "./structured-data.ts";

/** Points agents from each docs page to its Markdown copy, and adds schema.org JSON-LD. */
export const onRequest = defineRouteMiddleware(async ({ locals: { starlightRoute } }) => {
  const { id, data } = starlightRoute.entry;
  if (!HIDDEN_PAGES.includes(id)) {
    starlightRoute.head.push({
      tag: "script",
      attrs: { type: "application/ld+json" },
      content: JSON.stringify(structuredData(id, data.title, data.description)).replace(/</g, "\\u003c"),
    });
  }
  const href = await markdownCopyOf(starlightRoute.entry.id);
  if (!href) return;
  starlightRoute.head.push({
    tag: "link",
    attrs: { rel: "alternate", type: "text/markdown", href },
  });
});
