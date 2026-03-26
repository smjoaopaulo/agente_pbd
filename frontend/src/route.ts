import NextAuth, { NextAuthOptions } from "next-auth";
import CredentialsProvider from "next-auth/providers/credentials";
import { sign } from "jsonwebtoken";

// Segredos vindos do ambiente
const JWT_SECRET = process.env.JWT_SECRET || "sua_chave_secreta_padrao_local";
const NEXTAUTH_SECRET = process.env.NEXTAUTH_SECRET || "chave_aleatoria_para_cookies";

export const authOptions: NextAuthOptions = {
  // 1. Configuração da estratégia de sessão (CRUCIAL para Credentials)
  session: {
    strategy: "jwt",
    maxAge: 24 * 60 * 60, // 24 horas
  },

  // 2. Provedores de Autenticação
  providers: [
    CredentialsProvider({
      name: "Acesso Interno",
      credentials: {
        username: { label: "Usuário", type: "text" },
        password: { label: "Senha", type: "password" }
      },
      async authorize(credentials) {
        // Lendo do Railway ou do .env
        const ADMIN_USER = process.env.ADMIN_USER || "auditor";
        const ADMIN_PASS = process.env.ADMIN_PASS || "senha123";

        if (
          credentials?.username === ADMIN_USER && 
          credentials?.password === ADMIN_PASS
        ) {
          // O objeto retornado aqui vira o 'user' nos callbacks abaixo
          return { 
            id: "1", 
            name: "Auditor Oficial", 
            email: "auditor@sistema.com" 
          };
        }
        
        // Retornar null impede a criação da sessão
        return null;
      }
    })
  ],

  // 3. Callbacks para processar o Token e a Sessão
  callbacks: {
    async jwt({ token, user }) {
      // 'user' só está disponível no momento do login inicial
      if (user) {
        const payload = {
          sub: user.id,
          email: user.email,
          name: user.name,
          iat: Math.floor(Date.now() / 1000),
        };

        // Assinamos o token customizado que o seu FastAPI (avaliacao.py) vai validar
        token.accessToken = sign(payload, JWT_SECRET, { 
          algorithm: "HS256", 
          expiresIn: "24h" 
        });
      }
      return token;
    },
    async session({ session, token }: any) {
      // Passamos o accessToken do JWT para o objeto de sessão do Frontend
      if (token) {
        session.accessToken = token.accessToken;
      }
      return session;
    }
  },

  // 4. Configurações de Segurança e Cookies
  secret: NEXTAUTH_SECRET,
  
  // Força o uso de cookies seguros se estiver em HTTPS (Railway)
  cookies: {
    sessionToken: {
      name: process.env.NODE_ENV === "production" ? `__Secure-next-auth.session-token` : `next-auth.session-token`,
      options: {
        httpOnly: true,
        sameSite: 'lax',
        path: '/',
        secure: process.env.NODE_ENV === "production"
      }
    }
  },

  // 5. Páginas Customizadas (Opcional)
  pages: {
    signIn: "/", // Se o login falhar, ele volta para a sua home
    error: "/",  // Em caso de erro, também volta para a home
  }
};

const handler = NextAuth(authOptions);

// Exportações para o App Router do Next.js
export { handler as GET, handler as POST };