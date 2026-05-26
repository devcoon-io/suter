export async function callOpenAI({ apiKey, model, system, messages }) {
  if (!apiKey) throw new Error("OPENAI_API_KEY is not set");

  const res = await fetch("https://api.openai.com/v1/chat/completions", {
    method: "POST",
    headers: {
      Authorization: `Bearer ${apiKey}`,
      "content-type": "application/json",
    },
    body: JSON.stringify({
      model: model || "gpt-4o-mini",
      stream: true,
      messages: [{ role: "system", content: system }, ...messages],
    }),
  });

  if (!res.ok || !res.body) {
    const err = await res.text().catch(() => "");
    throw new Error(`OpenAI API ${res.status}: ${err}`);
  }

  return res.body
    .pipeThrough(new TextDecoderStream())
    .pipeThrough(parseOpenAISSE());
}

function parseOpenAISSE() {
  let buffer = "";
  return new TransformStream({
    transform(chunk, controller) {
      buffer += chunk;
      const lines = buffer.split("\n");
      buffer = lines.pop() ?? "";
      for (const line of lines) {
        if (!line.startsWith("data: ")) continue;
        const data = line.slice(6).trim();
        if (!data || data === "[DONE]") continue;
        try {
          const evt = JSON.parse(data);
          const text = evt.choices?.[0]?.delta?.content;
          if (text) controller.enqueue(text);
        } catch {
          // ignore malformed lines
        }
      }
    },
  });
}
