/** @odoo-module **/

import { onWillStart } from "@odoo/owl";
import { registry } from "@web/core/registry";
import { patch } from "@web/core/utils/patch";
import { user } from "@web/core/user";
import { websiteCustomMenus } from "@website/services/website_custom_menus";
import { NewContentSystrayItem } from "@website/client_actions/website_preview/new_content_systray_item";

registry.category("website_custom_menus").add("website_page_history.menu_version_history", {
    isDisplayed: (env) => {
        const website = env.services.website;
        return (
            !!website?.currentWebsite &&
            website.isDesigner &&
            (
                (!!website.currentWebsite.metadata?.mainObject &&
                 website.currentWebsite.metadata.mainObject.model === "website.page") ||
                !!website.currentWebsite.metadata?.viewXmlid
            )
        );
    },
});

patch(websiteCustomMenus, {
    dependencies: [...websiteCustomMenus.dependencies, "action"],
    start(env, deps) {
        const res = super.start(env, deps);
        const origOpen = res.open.bind(res);
        res.open = async (customMenu) => {
            if (customMenu.xmlid === "website_page_history.menu_version_history") {
                const { website, orm, action } = deps;
                const mainObject = website.currentWebsite.metadata?.mainObject;
                const path = website.currentLocation || website.currentWebsite.metadata?.path || "/";
                const act = await orm.call(
                    "website.page",
                    "action_open_version_history",
                    [],
                    {
                        website_id: website.currentWebsite.id,
                        main_object_model: mainObject?.model,
                        main_object_id: mainObject?.id,
                        view_xmlid: website.currentWebsite.metadata?.viewXmlid,
                        path: path,
                    }
                );
                if (act) {
                    return action.doAction(act);
                }
                return;
            }
            return origOpen(customMenu);
        };
        return res;
    },
});

patch(NewContentSystrayItem.prototype, {
    setup() {
        super.setup();
        onWillStart(async () => {
            if (!this.isDesigner) {
                this.isDesigner = await user.hasGroup(
                    "website_page_history.group_website_content_manager"
                );
            }
        });
    },
});
