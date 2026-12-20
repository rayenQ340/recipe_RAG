import { NextResponse, type NextRequest } from "next/server";

const AUTH_COOKIE = "access_token";
const AUTH_PAGES = ["/login", "/signup"];

const PROTECTED = ["/recipes", "/chef"];

/** Recipe and chef pages need an account; the login and sign-up pages send logged-in users to their recipes. */
export function middleware(request: NextRequest) {
  const loggedIn = request.cookies.has(AUTH_COOKIE);
  const path = request.nextUrl.pathname;

  if (!loggedIn && PROTECTED.some((page) => path.startsWith(page))) {
    return NextResponse.redirect(new URL("/login", request.url));
  }
  if (loggedIn && AUTH_PAGES.some((page) => path.startsWith(page))) {
    return NextResponse.redirect(new URL("/recipes", request.url));
  }
  return NextResponse.next();
}

export const config = { matcher: ["/recipes/:path*", "/chef/:path*", "/login", "/signup"] };
