import Markdown from "react-markdown";
import remarkGfm from "remark-gfm";

export function MarketDigest({ text, foldNews = false }: { text: string; foldNews?: boolean }) {
  const heading = foldNews ? /^#{2,3}\s+Diễn biến thị trường\s*$/im.exec(text) : null;
  if (heading) {
    return (
      <>
        <MarketDigest text={text.slice(0, heading.index)} />
        <details className="market-news-details">
          <summary>Diễn biến thị trường</summary>
          <MarketDigest text={text.slice(heading.index + heading[0].length)} />
        </details>
      </>
    );
  }
  return (
    <div className="market-digest">
      <Markdown
        skipHtml
        disallowedElements={["img"]}
        remarkPlugins={[remarkGfm]}
        components={{
          table: ({ children }) => (
            <div className="market-table-scroll" tabIndex={0} role="region" aria-label="Bảng thông tin thị trường">
              <table>{children}</table>
            </div>
          ),
        }}
      >
        {text}
      </Markdown>
    </div>
  );
}
