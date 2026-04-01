import NextAuth, { NextAuthOptions } from "next-auth";
import CredentialsProvider from "next-auth/providers/credentials";
import { sign } from "jsonwebtoken";

const JWT_SECRET = process.env.JWT_SECRET || "chave_padrao";
const NEXTAUTH_SECRET = process.env.NEXTAUTH_SECRET || "segredo_padrao";

export const authOptions: NextAuthOptions = {
  session: { strategy: "jwt" },
  providers: [
    CredentialsProvider({
      name: "Acesso Interno",
      credentials: {
        username: { label: "Usuário", type: "text" },
        password: { label: "Senha", type: "password" }
      },
      async authorize(credentials) {
        // Usa as variáveis exatas que você configurou no Railway
        const ADMIN_USER = process.env.ADMIN_USER; 
        const ADMIN_PASS = process.env.ADMIN_PASS;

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
        const payload = { sub: user.id, email: user.email, name: user.name, iat: Math.floor(Date.now() / 1000) };
        token.accessToken = sign(payload, JWT_SECRET, { algorithm: "HS256", expiresIn: "24h" });
      }
      return token;
    },
    async session({ session, token }: any) {
      if (token) { session.accessToken = token.accessToken; }
      return session;
    }
  },
  secret: NEXTAUTH_SECRET,
  // Cookies simplificados para evitar bloqueios no domínio .up.railway.app
  cookies: {
    sessionToken: {
      name: `next-auth.session-token`,
      options: { httpOnly: true, sameSite: "lax", path: "/", secure: true },
    },
  },
  pages: { signIn: "/", error: "/" },
  debug: true, // Mantém debug true para você ver logs detalhados no Railway
};

const handler = NextAuth(authOptions);
export { handler as GET, handler as POST };