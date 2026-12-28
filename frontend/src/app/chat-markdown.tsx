import Markdown from "react-markdown";
import remarkBreaks from "remark-breaks";
import remarkGfm from "remark-gfm";

export default function ChatMarkdown({ text }: { text: string }) {
  return (
    <Markdown
      skipHtml
      disallowedElements={["img", "input"]}
      remarkPlugins={[remarkGfm, remarkBreaks]}
      urlTransform={(url) => /^https?:\/\//i.test(url) ? url : ""}
      components={{
        a: ({ href, children }) => href
          ? <a href={href} target="_blank" rel="noopener noreferrer">{children}</a>
          : <span>{children}</span>,
        table: ({ children }) => (
          <div className="markdown-table" role="region" aria-label="Response table" tabIndex={0}>
            <table>{children}</table>
          </div>
        ),
      }}
    >{text}</Markdown>
  );
}
