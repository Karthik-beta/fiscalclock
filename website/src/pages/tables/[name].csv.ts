// SPDX-FileCopyrightText: The fiscalclock contributors
// SPDX-License-Identifier: MIT OR Apache-2.0
import type { APIRoute, GetStaticPaths, InferGetStaticPropsType } from "astro";
import { tables } from "../../lib/calendar-tables";

export const getStaticPaths = (() => tables.map((table) => ({ params: { name: table.name }, props: { csv: table.csv } }))) satisfies GetStaticPaths;

type Props = InferGetStaticPropsType<typeof getStaticPaths>;

export const GET: APIRoute<Props> = ({ props: { csv } }) => new Response(csv, { headers: { "Content-Type": "text/csv; charset=utf-8" } });
