/** The page a URL shows, ignoring the company tab and the query string: switching tabs keeps focus on the tablist. */
export const pageKey = (pathname: string) => pathname.replace(/^(\/c\/[^/]+)\/[^/]*$/, '$1').toUpperCase()
