import ReactMarkdown from "react-markdown";
import rehypeHighlight from "rehype-highlight";
import "highlight.js/styles/github-dark.css";

type Props = {
  children: string;
  /** Render without a wrapping <p>, for short texts inside labels and buttons. */
  inline?: boolean;
};

// Safe by default: react-markdown does not render raw HTML from the source, so question
// content cannot inject scripts. Only fenced code blocks with a language are highlighted.
export function Markdown({ children, inline = false }: Props) {
  return (
    <ReactMarkdown
      rehypePlugins={[rehypeHighlight]}
      components={inline ? { p: ({ children: c }) => <>{c}</> } : undefined}
    >
      {children}
    </ReactMarkdown>
  );
}
