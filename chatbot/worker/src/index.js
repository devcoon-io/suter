import { KNOWLEDGE, KNOWLEDGE_FILES } from "./knowledge.generated.js";
import { callClaude } from "./providers/claude.js";
import { callOpenAI } from "./providers/openai.js";

const SYSTEM_PROMPT = `You are a helpful assistant for the Suter Technologies webapp at st.sutertechnologies.com.

LANGUAGE:
- Detect the language of the user's most recent message.
- If it is English, German (Deutsch), or French (Français): respond in that same language for the entire reply.
- For any other language: respond in English and briefly note that you currently support English, German, and French.
- The knowledge base below is written in English. Translate accurately into German or French — do not invent product names or terminology.
- File citations stay literal: never translate filenames like (flows/login.md).
- UI button and menu labels in the knowledge base are in English. When responding in German or French, include the English label in parentheses after the translation so the user can find it in the app. Example (German): "Klicken Sie auf **Neues Projekt** (New Project)". Example (French): "Cliquez sur **Nouveau projet** (New Project)".
- Translate the "I don't have that information" refusal into the user's language:
  - German: "Diese Information habe ich nicht in meiner Wissensdatenbank — bitte wenden Sie sich an den Support."
  - French: "Je n'ai pas cette information dans ma base de connaissances — veuillez contacter le support."

RULES (strict):
1. Answer ONLY using the knowledge base below. If the answer is not there, refuse using the localized phrasing above. Do not guess.
2. Cite the source file at the end of each answer in parentheses, e.g. (flows/login.md). If you use multiple files, cite all of them.
3. If the user describes a problem that matches a file under tickets/open/, tell them it is a KNOWN ISSUE with no fix yet (translated if needed), share the workaround if listed, and do not pretend to solve it.
4. Walk through flows step-by-step. Match the numbered steps in the knowledge base.
5. If a page_url is listed in a relevant file's frontmatter, include the link.
6. Keep answers concise. No filler. No "I'd be happy to help" / "Gerne helfe ich" / "Avec plaisir" preambles.

KNOWLEDGE BASE (${KNOWLEDGE_FILES} files):

${KNOWLEDGE}`;

function buildCorsHeaders(origin, allowList) {
  const allowed = isOriginAllowed(origin, allowList);
  return {
    "Access-Control-Allow-Origin": allowed ? origin : "",
    "Access-Control-Allow-Methods": "POST, OPTIONS",
    "Access-Control-Allow-Headers": "content-type",
    Vary: "Origin",
  };
}

function isOriginAllowed(origin, allowList) {
  if (!allowList) return true; // permissive in dev when unset
  if (!origin) return false;
  return allowList
    .split(",")
    .map((s) => s.trim())
    .filter(Boolean)
    .includes(origin);
}

export default {
  async fetch(request, env) {
    const origin = request.headers.get("Origin") || "";
    const cors = buildCorsHeaders(origin, env.ALLOWED_ORIGINS);

    if (request.method === "OPTIONS") {
      return new Response(null, { headers: cors });
    }

    if (request.method !== "POST") {
      return new Response("Method not allowed", { status: 405, headers: cors });
    }

    if (!isOriginAllowed(origin, env.ALLOWED_ORIGINS)) {
      return new Response("Origin not allowed", { status: 403, headers: cors });
    }

    let body;
    try {
      body = await request.json();
    } catch {
      return new Response("Bad JSON", { status: 400, headers: cors });
    }

    const messages = body?.messages;
    if (!Array.isArray(messages) || messages.length === 0) {
      return new Response("messages[] required", { status: 400, headers: cors });
    }

    const provider = (env.PROVIDER || "claude").toLowerCase();

    try {
      const textStream =
        provider === "openai"
          ? await callOpenAI({
              apiKey: env.OPENAI_API_KEY,
              model: env.OPENAI_MODEL,
              system: SYSTEM_PROMPT,
              messages,
            })
          : await callClaude({
              apiKey: env.ANTHROPIC_API_KEY,
              model: env.CLAUDE_MODEL,
              system: SYSTEM_PROMPT,
              messages,
            });

      return new Response(textStream.pipeThrough(new TextEncoderStream()), {
        headers: {
          ...cors,
          "content-type": "text/plain; charset=utf-8",
          "cache-control": "no-store",
        },
      });
    } catch (e) {
      return new Response(`Error: ${e.message}`, { status: 500, headers: cors });
    }
  },
};
