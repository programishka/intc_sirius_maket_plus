import ReactMarkdown, { type Components } from "react-markdown";
import remarkGfm from "remark-gfm";
import styles from "./markdown.module.css";

const allowedElements = [
  "p", "br", "hr", "h1", "h2", "h3", "h4", "h5", "h6", "strong", "em", "del", "a", "ul", "ol", "li", "blockquote", "code", "pre",
  "table", "thead", "tbody", "tr", "th", "td", "input",
];

const safeProtocols = new Set(["http:", "https:", "mailto:"]);

function safeUrl(url: string) {
  const parsed = URL.parse(url);
  return parsed && safeProtocols.has(parsed.protocol) ? url : "";
}

const components: Components = {
  h1: ({ node: _, ...props }) => <h3 {...props} />,
  h2: ({ node: _, ...props }) => <h3 {...props} />,
  h3: ({ node: _, ...props }) => <h3 {...props} />,
  h4: ({ node: _, ...props }) => <h4 {...props} />,
  h5: ({ node: _, ...props }) => <h4 {...props} />,
  h6: ({ node: _, ...props }) => <h4 {...props} />,
  a: ({ node: _, href, ...props }) => href
    ? <a {...props} href={href} {...(href.startsWith("mailto:") ? {} : { target: "_blank", rel: "noopener noreferrer" })} />
    : <span>{props.children}</span>,
};

/** Отрисовывает недоверенный Markdown без сырого HTML, изображений и небезопасных ссылок. */
export function Markdown({ children, className }: { children: string; className?: string }) {
  return (
    <div className={className ? `${styles.markdown} ${className}` : styles.markdown}>
      <ReactMarkdown remarkPlugins={[remarkGfm]} components={components} skipHtml
        allowedElements={allowedElements} unwrapDisallowed={false} urlTransform={safeUrl}>
        {children}
      </ReactMarkdown>
    </div>
  );
}
