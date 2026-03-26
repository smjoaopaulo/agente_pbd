import NextAuth, { NextAuthOptions } from "next-auth";
import CredentialsProvider from "next-auth/providers/credentials";
import { sign } from "jsonwebtoken";

const JWT_SECRET = process.env.JWT_SECRET || "sua_chave_secreta_padrao_local";
const NEXTAUTH_SECRET = process.env.NEXTAUTH_SECRET || "chave_aleatoria_para_cookies";
const useSecureCookies = process.env.NODE_ENV === "production";

export const authOptions: NextAuthOptions = {
  session: {
    strategy: "jwt",
    maxAge: 24 * 60 * 60, 
  },
  providers: [
    CredentialsProvider({
      name: "Acesso Interno",
      credentials: {
        username: { label: "Usuário", type: "text" },
        password: { label: "Senha", type: "password" }
      },
      async authorize(credentials) {
        const ADMIN_USER = process.env.ADMIN_USER || "auditor";
        const ADMIN_PASS = process.env.ADMIN_PASS || "senha123";

        if (credentials?.username === ADMIN_USER && credentials?.password === ADMIN_PASS) {
          return { id: "1", name: "Auditor Oficial", email: "auditor@sistema.com" };
        }
        return null;
      }
    })
  ],
  callbacks: {
    async jwt({ token, user }) {
      if (user) {
        const payload = {
          sub: user.id,
          email: user.email,
          name: user.name,
          iat: Math.floor(Date.now() / 1000),
        };
        token.accessToken = sign(payload, JWT_SECRET, { algorithm: "HS256", expiresIn: "24h" });
      }
      return token;
    },
    async session({ session, token }: any) {
      if (token) {
        session.accessToken = token.accessToken;
      }
      return session;
    }
  },
  secret: NEXTAUTH_SECRET,
  useSecureCookies: useSecureCookies,
  cookies: {
    sessionToken: {
      name: useSecureCookies ? `__Secure-next-auth.session-token` : `next-auth.session-token`,
      options: {
        httpOnly: true,
        sameSite: "lax",
        path: "/",
        secure: useSecureCookies,
      },
    },
  },
  pages: {
    signIn: "/", 
    error: "/", // Redireciona para a home em caso de erro para evitar a tela de erro do sistema
  },
  debug: true, 
};

const handler = NextAuth(authOptions);
export { handler as GET, handler as POST };