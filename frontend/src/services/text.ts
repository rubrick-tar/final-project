const OPERAND = /[\p{L}\p{N})(]/u

function isMultiplication(before: string | undefined, after: string | undefined) {
  if (before === ' ' && after === ' ') return true
  return before !== undefined && after !== undefined && OPERAND.test(before) && OPERAND.test(after)
}

export function plainText(text: string) {
  return text
    .replace(/^(\s*)\*\s+/gm, '$1- ')
    .replace(/\*+/g, (stars, offset: number, whole: string) =>
      isMultiplication(whole[offset - 1], whole[offset + stars.length]) ? stars : '',
    )
    .replace(/`/g, '')
    .replace(/^#{1,6}\s+/gm, '')
}
