// SPDX-FileCopyrightText: The fiscalclock contributors
// SPDX-License-Identifier: MIT OR Apache-2.0
// schema.org JSON-LD for search and answer engines. The author is the Person entity on
// karthik.nz, referenced by @id so the sites form one graph.
import { SITE, pagePath } from "./paths.ts";

const site = `${SITE}/`;
const repo = "https://github.com/Karthik-beta/fiscalclock";
const author = {
  "@type": "Person",
  "@id": "https://karthik.nz/#person",
  name: "Karthik Parameshwara",
  url: "https://karthik.nz/",
};

export function structuredData(id: string, title: string, description?: string): object {
  const url = `${SITE}${pagePath(id)}`;
  if (url === site) {
    return {
      "@context": "https://schema.org",
      "@graph": [
        { "@type": "WebSite", "@id": `${site}#website`, url: site, name: "fiscalclock", description, publisher: author },
        {
          "@type": ["SoftwareApplication", "SoftwareSourceCode"],
          "@id": `${site}#software`,
          name: "fiscalclock",
          description,
          url: site,
          applicationCategory: "DeveloperApplication",
          operatingSystem: "Linux, macOS, Windows",
          programmingLanguage: ["Rust", "Python", "JavaScript"],
          codeRepository: repo,
          license: ["https://opensource.org/licenses/MIT", "https://www.apache.org/licenses/LICENSE-2.0"],
          isAccessibleForFree: true,
          offers: { "@type": "Offer", price: "0", priceCurrency: "USD" },
          author,
          sameAs: [
            repo,
            "https://crates.io/crates/fiscalclock",
            "https://pypi.org/project/fiscalclock/",
            "https://www.npmjs.com/package/fiscalclock",
          ],
        },
      ],
    };
  }
  return {
    "@context": "https://schema.org",
    "@graph": [
      {
        "@type": "BreadcrumbList",
        itemListElement: [
          { "@type": "ListItem", position: 1, name: "fiscalclock", item: site },
          { "@type": "ListItem", position: 2, name: title, item: url },
        ],
      },
      {
        "@type": "TechArticle",
        "@id": `${url}#article`,
        headline: title,
        description,
        url,
        author,
        isPartOf: { "@id": `${site}#website` },
        about: { "@id": `${site}#software` },
      },
    ],
  };
}
