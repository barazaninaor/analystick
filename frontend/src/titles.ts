import { cloneElement, isValidElement, type ReactElement, type ReactNode } from "react";

const SMALL = new Set("a an the and or but nor of to in on at by for from with as per vs into over than it its any is are if".split(" "));

/** Title case for every heading: "Is it a good business?" becomes "Is it a Good Business?". Words that already have a capital stay as they are. */
export function titleCase(text: string): string {
  let start = true;
  return text.split(/(\s+)/).map((word) => {
    if (!word.trim()) return word;
    const first = start;
    start = /[:?.]$/.test(word) && !/^\w\.$/.test(word);
    return word.split("-").map((part, i) => {
      if (/[A-Z]/.test(part)) return part;
      const bare = part.replace(/[^a-z']/g, "");
      return SMALL.has(bare) && !(first && i === 0) ? part : part.replace(/^([^a-z0-9]*)([a-z])/, (_, before: string, letter: string) => before + letter.toUpperCase());
    }).join("-");
  }).join("");
}

/** The same for a label that may be wrapped in a link. */
export function titled(node: ReactNode): ReactNode {
  if (typeof node === "string") return titleCase(node);
  if (isValidElement(node)) {
    const element = node as ReactElement<{ children?: ReactNode }>;
    if (typeof element.props.children === "string") return cloneElement(element, undefined, titleCase(element.props.children));
  }
  return node;
}
