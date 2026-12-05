import { NextRequest, NextResponse } from "next/server";
export function middleware(request: NextRequest) {
  if (process.env.QUANTLAB_PUBLIC_DEMO !== "1") return NextResponse.next();
  const path = request.nextUrl.pathname;
  if (path === "/demo") return NextResponse.next();
  if (path === "/") return NextResponse.redirect(new URL("/demo", request.url));
  return new NextResponse("Not available in restricted demo", {status:404});
}
export const config = {matcher:["/((?!_next/static|_next/image|favicon.ico).*)"]};
