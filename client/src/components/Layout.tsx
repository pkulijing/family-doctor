import { Outlet, useNavigate, useLocation } from 'react-router-dom';
import { TabBar } from 'antd-mobile';
import {
  AppOutline,
  UserOutline,
  FileOutline,
  HeartOutline,
} from 'antd-mobile-icons';

const tabs = [
  { key: '/', title: '首页', icon: <AppOutline /> },
  { key: '/members', title: '成员', icon: <UserOutline /> },
  { key: '/records', title: '记录', icon: <FileOutline /> },
];

export default function Layout() {
  const navigate = useNavigate();
  const location = useLocation();

  // 检查是否在详情/表单页面，这些页面不显示底部导航
  const hideTabBar = ['/add', '/edit', '/symptoms'].some(
    (path) => location.pathname.includes(path) || /\/\w+\/[a-f0-9-]{36}$/.test(location.pathname)
  );

  return (
    <div className="app-container">
      <main className="app-main">
        <Outlet />
      </main>

      {!hideTabBar && (
        <TabBar
          activeKey={location.pathname}
          onChange={(key) => navigate(key)}
          className="app-tabbar"
        >
          {tabs.map((tab) => (
            <TabBar.Item key={tab.key} icon={tab.icon} title={tab.title} />
          ))}
        </TabBar>
      )}
    </div>
  );
}
