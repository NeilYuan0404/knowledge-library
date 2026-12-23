import ReactMarkdown from "react-markdown"

/**
 * A Document's Markdown, rendered. Raw HTML in it is not rendered and
 * react-markdown drops unsafe link targets such as `javascript:`, so nothing
 * a publisher writes runs in a reader's browser.
 */
export function Markdown({ children }: { children: string }) {
  return (
    <article className="markdown">
      <ReactMarkdown skipHtml>{children}</ReactMarkdown>
    </article>
  )
}
